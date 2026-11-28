"""Session-backed shopping cart. Lines are keyed by product + size + colour."""
from decimal import Decimal

from django.conf import settings

from .models import Coupon, Product


class Cart:
    SESSION_KEY = "cart"
    COUPON_KEY = "coupon"

    def __init__(self, request):
        self.session = request.session
        self.data = self.session.get(self.SESSION_KEY, {})
        self._lines = None

    # -- helpers
    @staticmethod
    def make_key(product_id, size, color):
        return f"{product_id}|{size}|{color}"

    def _save(self):
        self.session[self.SESSION_KEY] = self.data
        self.session.modified = True
        self._lines = None

    # -- mutations
    def add(self, product, size, color, qty):
        key = self.make_key(product.id, size, color)
        current = self.data.get(key, {}).get("qty", 0)
        new_qty = max(1, min(current + qty, product.stock, settings.MAX_CART_QTY))
        self.data[key] = {"pid": product.id, "size": size, "color": color, "qty": new_qty}
        self._save()
        return new_qty

    def set_quantity(self, key, qty):
        if key not in self.data:
            return
        if qty <= 0:
            del self.data[key]
        else:
            self.data[key]["qty"] = min(qty, settings.MAX_CART_QTY)
        self._save()

    def remove(self, key):
        if key in self.data:
            del self.data[key]
            self._save()

    def clear(self):
        self.session.pop(self.SESSION_KEY, None)
        self.session.pop(self.COUPON_KEY, None)
        self.data = {}
        self._lines = None
        self.session.modified = True

    # -- coupon
    @property
    def coupon_code(self):
        return self.session.get(self.COUPON_KEY, "")

    def set_coupon(self, code):
        if code:
            self.session[self.COUPON_KEY] = code
        else:
            self.session.pop(self.COUPON_KEY, None)
        self.session.modified = True

    # -- reading
    @property
    def count(self):
        return sum(v.get("qty", 0) for v in self.data.values())

    def lines(self):
        if self._lines is not None:
            return self._lines
        ids = {v["pid"] for v in self.data.values()}
        products = {
            p.id: p for p in Product.objects.active().filter(id__in=ids).prefetch_related("images")
        }
        lines, stale = [], []
        for key, v in self.data.items():
            product = products.get(v["pid"])
            if product is None:
                stale.append(key)
                continue
            usable = min(v["qty"], product.stock)
            lines.append(
                {
                    "key": key,
                    "product": product,
                    "size": v["size"],
                    "color": v["color"],
                    "qty": v["qty"],
                    "usable_qty": usable,
                    "unit": product.current_price,
                    "total": product.current_price * usable,
                    "issue": v["qty"] > product.stock,
                }
            )
        for key in stale:
            del self.data[key]
        if stale:
            self._save()
        self._lines = lines
        return lines

    def subtotal(self):
        return sum((l["total"] for l in self.lines()), Decimal("0"))

    def totals(self, site):
        subtotal = self.subtotal()
        coupon, coupon_error, discount = None, "", Decimal("0")
        code = self.coupon_code
        if code:
            found = Coupon.objects.filter(code__iexact=code).first()
            if found is None:
                coupon_error = "That code was not found."
            else:
                coupon_error = found.validate_coupon(subtotal) or ""
                if not coupon_error:
                    coupon = found
                    discount = found.discount_for(subtotal)
        free_after = site.free_shipping_above
        if subtotal == 0 or (free_after and free_after > 0 and subtotal >= free_after):
            shipping = Decimal("0")
        else:
            shipping = site.shipping_fee
        total = subtotal - discount + shipping
        remaining_for_free = (
            max(Decimal("0"), free_after - subtotal) if free_after and free_after > 0 and subtotal > 0 else None
        )
        return {
            "subtotal": subtotal,
            "discount": discount,
            "shipping": shipping,
            "total": total,
            "coupon": coupon,
            "coupon_error": coupon_error,
            "remaining_for_free": remaining_for_free,
        }
