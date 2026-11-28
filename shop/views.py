import json
import re
import time
from decimal import Decimal
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login as auth_login
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import F, Q
from django.db.models.functions import Coalesce
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import chatbot as chatbot_engine
from .cart import Cart
from .context_processors import get_site
from .forms import (
    AccountForm, CheckoutForm, ContactForm, NewsletterForm, ProfileForm, RegisterForm, ReviewForm, TrackForm,
)
from .models import (
    Banner, Category, FAQ, Order, OrderItem, Product, Review, Subscriber, Wishlist, get_profile, money_text, split_csv,
)

SIZE_ORDER = ["XXS", "XS", "S", "M", "L", "XL", "XXL", "3XL", "Free size"]
SORTS = {
    "newest": ("-created_at", "Newest"),
    "price_asc": ("eff_price", "Price: low to high"),
    "price_desc": ("-eff_price", "Price: high to low"),
    "name": ("name", "Name A to Z"),
}


# ------------------------------------------------------------------ helpers
def _int(value, default=None):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _decimal(value):
    try:
        return Decimal(str(value).strip())
    except Exception:
        return None


def _csv_regex(value):
    return r"(^|,)\s*" + re.escape(value) + r"\s*(,|$)"


def _safe_back(request, fallback="home"):
    target = request.META.get("HTTP_REFERER", "")
    if target and url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}):
        return redirect(target)
    return redirect(fallback)


def page_not_found(request, exception=None):
    return render(request, "404.html", status=404)


def permission_denied(request, exception=None):
    return render(request, "403.html", status=403)


# ------------------------------------------------------------------ catalogue
def _listing(request, qs, heading, intro="", category=None, empty_hint=""):
    qs = (
        qs.active()
        .annotate(eff_price=Coalesce("discount_price", "price"))
        .select_related("category")
        .prefetch_related("images")
    )
    g = request.GET
    q = g.get("q", "").strip()
    if q:
        qs = qs.filter(
            Q(name__icontains=q) | Q(sku__icontains=q) | Q(description__icontains=q) | Q(category__name__icontains=q)
        )
    cat = g.get("category", "")
    if cat and category is None:
        qs = qs.filter(category__slug=cat)
    lo, hi = _decimal(g.get("min", "")), _decimal(g.get("max", ""))
    if lo is not None:
        qs = qs.filter(eff_price__gte=lo)
    if hi is not None:
        qs = qs.filter(eff_price__lte=hi)
    size, color = g.get("size", ""), g.get("color", "")
    if size:
        qs = qs.filter(sizes__iregex=_csv_regex(size))
    if color:
        qs = qs.filter(colors__iregex=_csv_regex(color))
    available = g.get("available") == "1"
    if available:
        qs = qs.filter(stock__gt=0)
    sort = g.get("sort", "newest")
    if sort not in SORTS:
        sort = "newest"
    qs = qs.order_by(SORTS[sort][0], "-id")

    sizes, colors = set(), set()
    for s, c in Product.objects.active().values_list("sizes", "colors"):
        sizes.update(split_csv(s))
        colors.update(split_csv(c))
    sizes = sorted(sizes, key=lambda s: (SIZE_ORDER.index(s) if s in SIZE_ORDER else 99, s))

    paginator = Paginator(qs, 12)
    page_obj = paginator.get_page(g.get("page"))
    params = g.copy()
    params.pop("page", None)

    return render(
        request,
        "shop/product_list.html",
        {
            "heading": heading,
            "intro": intro,
            "page_obj": page_obj,
            "products": page_obj.object_list,
            "total": paginator.count,
            "categories": Category.objects.filter(is_active=True),
            "active_category": category,
            "sizes": sizes,
            "colors": sorted(colors),
            "sort_options": [(k, v[1]) for k, v in SORTS.items()],
            "cur": {"q": q, "category": cat, "min": g.get("min", ""), "max": g.get("max", ""),
                    "size": size, "color": color, "available": available, "sort": sort},
            "qs": params.urlencode(),
            "has_filters": any([q, cat, lo is not None, hi is not None, size, color, available]),
            "empty_hint": empty_hint,
        },
    )


def home(request):
    base = Product.objects.active().prefetch_related("images").select_related("category")
    return render(
        request,
        "shop/home.html",
        {
            "banners": Banner.objects.filter(is_active=True),
            "categories": Category.objects.filter(is_active=True)[:6],
            "new_products": base.filter(is_new_arrival=True)[:4],
            "best_products": base.filter(is_best_seller=True)[:4],
            "testimonials": Review.objects.filter(is_approved=True, rating__gte=4).exclude(comment="").select_related("product")[:3],
        },
    )


def shop_all(request):
    return _listing(request, Product.objects.all(), "Shop all", "Every piece in the boutique, in one place.")


def new_arrivals(request):
    return _listing(request, Product.objects.filter(is_new_arrival=True), "New arrivals", "Fresh in this season.")


def best_sellers(request):
    return _listing(request, Product.objects.filter(is_best_seller=True), "Best sellers", "The pieces our customers come back for.")


def category_detail(request, slug):
    category = get_object_or_404(Category, slug=slug, is_active=True)
    return _listing(
        request, Product.objects.filter(category=category), category.name, category.description, category=category
    )


def product_detail(request, slug):
    base = Product.objects.all() if request.user.is_staff else Product.objects.active()
    product = get_object_or_404(base.select_related("category").prefetch_related("images"), slug=slug)
    related = (
        Product.objects.active().filter(category=product.category).exclude(pk=product.pk)
        .prefetch_related("images").select_related("category")[:4]
    )
    seen = [i for i in request.session.get("recent", []) if i != product.pk]
    order_map = {pk: n for n, pk in enumerate(seen[:4])}
    recent = sorted(
        Product.objects.active().filter(pk__in=seen[:4]).prefetch_related("images").select_related("category"),
        key=lambda p: order_map[p.pk],
    )
    if product.is_active:
        request.session["recent"] = ([product.pk] + seen)[:8]
    rating = product.rating_data()
    can_review, review_form = False, None
    if request.user.is_authenticated:
        can_review = not product.reviews.filter(user=request.user).exists()
        review_form = ReviewForm() if can_review else None
    return render(
        request, "shop/product_detail.html",
        {"product": product, "related": related, "recent": recent,
         "reviews": product.reviews.filter(is_approved=True)[:20],
         "rating": rating, "can_review": can_review, "review_form": review_form},
    )


@login_required
@require_POST
def review_add(request, slug):
    product = get_object_or_404(Product.objects.active(), slug=slug)
    if product.reviews.filter(user=request.user).exists():
        messages.info(request, "You've already reviewed this piece. Thank you!")
        return redirect(product.get_absolute_url())
    form = ReviewForm(request.POST)
    if form.is_valid():
        verified = OrderItem.objects.filter(order__user=request.user, product=product).exclude(order__status=Order.CANCELLED).exists()
        review = form.save(commit=False)
        review.product, review.user, review.verified = product, request.user, verified
        review.name = request.user.first_name or "Customer"
        review.save()
        messages.success(request, "Thank you for your review.")
    else:
        messages.error(request, "Please choose a rating and write a short comment.")
    return redirect(product.get_absolute_url() + "#reviews")


@require_POST
def newsletter(request):
    form = NewsletterForm(request.POST)
    if form.is_valid():
        _, created = Subscriber.objects.get_or_create(email=form.cleaned_data["email"].lower())
        messages.success(request, "You're on the list. Welcome!" if created else "You're already subscribed.")
    else:
        messages.error(request, "Please enter a valid email address.")
    return _safe_back(request, "home")


@login_required
def order_invoice(request, number):
    qs = Order.objects.prefetch_related("items")
    order = get_object_or_404(qs, order_number=number) if request.user.is_staff else get_object_or_404(qs, order_number=number, user=request.user)
    return render(request, "shop/invoice.html", {"order": order})


# ------------------------------------------------------------------ static-ish pages
def about(request):
    story = [p.strip() for p in get_site(request).about_story.split("\n\n") if p.strip()]
    return render(request, "shop/about.html", {"story": story})


def faq(request):
    return render(request, "shop/faq.html", {"faqs": FAQ.objects.filter(is_active=True)})


def contact(request):
    form = ContactForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        enquiry = form.save()
        site = get_site(request)
        if site.email:
            send_mail(
                f"New enquiry: {enquiry.subject}",
                f"From {enquiry.name} <{enquiry.email}> {enquiry.phone}\n\n{enquiry.message}",
                settings.DEFAULT_FROM_EMAIL, [site.email], fail_silently=True,
            )
        messages.success(request, "Thank you, your message is with us. We usually reply within a day.")
        return redirect("contact")
    return render(request, "shop/contact.html", {"form": form})


# ------------------------------------------------------------------ wishlist
def wishlist_toggle(request, pk):
    ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"
    if request.method != "POST":
        return redirect("wishlist")
    if not request.user.is_authenticated:
        if ajax:
            return JsonResponse({"login": reverse("login")}, status=401)
        messages.info(request, "Please sign in to save items to your wishlist.")
        back = request.META.get("HTTP_REFERER", "")
        if back and url_has_allowed_host_and_scheme(back, {request.get_host()}):
            return redirect(f"{reverse('login')}?next={quote(back)}")
        return redirect("login")
    product = get_object_or_404(Product.objects.active(), pk=pk)
    obj, created = Wishlist.objects.get_or_create(user=request.user, product=product)
    if not created:
        obj.delete()
    if ajax:
        return JsonResponse({"wished": created, "count": Wishlist.objects.filter(user=request.user).count()})
    return _safe_back(request, "wishlist")


@login_required
def wishlist(request):
    items = Wishlist.objects.filter(user=request.user, product__is_active=True).select_related("product__category")
    products = [w.product for w in items]
    imgs = Product.objects.filter(pk__in=[p.pk for p in products]).prefetch_related("images")
    by_id = {p.pk: p for p in imgs}
    return render(request, "shop/wishlist.html", {"products": [by_id[p.pk] for p in products if p.pk in by_id]})


# ------------------------------------------------------------------ cart
def cart_view(request):
    cart = Cart(request)
    site = get_site(request)
    totals = cart.totals(site)
    return render(
        request, "shop/cart.html",
        {"lines": cart.lines(), "t": totals, "coupon_code": cart.coupon_code,
         "has_issue": any(l["issue"] for l in cart.lines())},
    )


@require_POST
def cart_add(request):
    pid = _int(request.POST.get("product_id"))
    product = get_object_or_404(Product.objects.active(), pk=pid)
    back = product.get_absolute_url()
    size = request.POST.get("size", "").strip()
    color = request.POST.get("color", "").strip()
    if product.size_list and size not in product.size_list:
        messages.error(request, "Please choose a size.")
        return redirect(back)
    if product.color_list and color not in product.color_list:
        messages.error(request, "Please choose a colour.")
        return redirect(back)
    if not product.size_list:
        size = ""
    if not product.color_list:
        color = ""
    if not product.in_stock:
        messages.error(request, "Sorry, this piece is sold out.")
        return redirect(back)
    qty = max(1, min(_int(request.POST.get("qty"), 1), settings.MAX_CART_QTY))
    cart = Cart(request)
    new_qty = cart.add(product, size, color, qty)
    if new_qty < qty:
        messages.warning(request, f"Only {new_qty} available, so we've set the quantity to {new_qty}.")
    else:
        messages.success(request, f"Added {product.name} to your cart.")
    return redirect("checkout" if request.POST.get("buy_now") else "cart")


@require_POST
def cart_update(request):
    Cart(request).set_quantity(request.POST.get("key", ""), _int(request.POST.get("qty"), 1))
    return redirect("cart")


@require_POST
def cart_remove(request):
    Cart(request).remove(request.POST.get("key", ""))
    return redirect("cart")


@require_POST
def cart_coupon(request):
    cart = Cart(request)
    if request.POST.get("remove"):
        cart.set_coupon("")
        messages.info(request, "Coupon removed.")
        return redirect("cart")
    code = request.POST.get("code", "").strip().upper()[:30]
    cart.set_coupon(code)
    totals = cart.totals(get_site(request))
    if not code:
        messages.error(request, "Enter a coupon code first.")
    elif totals["coupon_error"]:
        messages.error(request, totals["coupon_error"])
        cart.set_coupon("")
    else:
        messages.success(request, f"Coupon {code} applied.")
    return redirect("cart")


# ------------------------------------------------------------------ checkout
class StockError(Exception):
    pass


def _place_order(request, cart, data, site):
    lines = cart.lines()
    with transaction.atomic():
        locked = {p.id: p for p in Product.objects.select_for_update().filter(id__in=[l["product"].id for l in lines])}
        for l in lines:
            p = locked[l["product"].id]
            if p.stock < l["qty"]:
                raise StockError(f"{p.name} only has {p.stock} left.")
        totals = cart.totals(site)
        order = Order.objects.create(
            user=request.user,
            full_name=data["full_name"], email=data["email"], phone=data["phone"],
            address=data["address"], city=data["city"], state=data["state"], pincode=data["pincode"],
            notes=data.get("notes", ""), payment_method=data["payment_method"],
            subtotal=totals["subtotal"], discount=totals["discount"], shipping=totals["shipping"],
            total=totals["total"], coupon_code=totals["coupon"].code if totals["coupon"] else "",
        )
        for l in lines:
            p = locked[l["product"].id]
            OrderItem.objects.create(
                order=order, product=p, name=p.name, sku=p.sku, size=l["size"], color=l["color"],
                unit_price=p.current_price, quantity=l["qty"],
            )
            Product.objects.filter(pk=p.pk).update(stock=F("stock") - l["qty"])
        if totals["coupon"]:
            type(totals["coupon"]).objects.filter(pk=totals["coupon"].pk).update(used_count=F("used_count") + 1)
        order.add_event(Order.PENDING, "We've received your order.")
    return order


@login_required
def checkout(request):
    cart = Cart(request)
    site = get_site(request)
    lines = cart.lines()
    if not lines:
        messages.info(request, "Your cart is empty.")
        return redirect("cart")
    if any(l["issue"] for l in lines):
        messages.error(request, "Some items in your cart are no longer available in the quantity you chose. Please review your cart.")
        return redirect("cart")
    totals = cart.totals(site)
    if request.method == "POST":
        form = CheckoutForm(request.POST)
        if form.is_valid():
            try:
                order = _place_order(request, cart, form.cleaned_data, site)
            except StockError as exc:
                messages.error(request, f"Sorry, {exc} Please update your cart.")
                return redirect("cart")
            profile = get_profile(request.user)
            d = form.cleaned_data
            changed = False
            for field in ("phone", "address", "city", "state", "pincode"):
                if not getattr(profile, field):
                    setattr(profile, field, d[field])
                    changed = True
            if changed:
                profile.save()
            cart.clear()
            request.session["last_order"] = order.order_number
            send_mail(
                f"Your {site.store_name} order {order.order_number}",
                f"Hi {order.full_name},\n\nThank you for your order. Total: {money_text(order.total)}.\n"
                f"Track it any time: {request.build_absolute_uri(reverse('track_order'))}\n\n{site.store_name}",
                settings.DEFAULT_FROM_EMAIL, [order.email], fail_silently=True,
            )
            return redirect("order_confirmation", number=order.order_number)
    else:
        profile = get_profile(request.user)
        form = CheckoutForm(
            initial={
                "full_name": request.user.get_full_name(), "email": request.user.email,
                "phone": profile.phone, "address": profile.address, "city": profile.city,
                "state": profile.state, "pincode": profile.pincode,
            }
        )
    return render(request, "shop/checkout.html", {"form": form, "lines": lines, "t": totals})


def order_confirmation(request, number):
    order = get_object_or_404(Order.objects.prefetch_related("items"), order_number=number)
    owner_ok = request.user.is_authenticated and order.user_id == request.user.id
    if not (owner_ok or request.session.get("last_order") == number):
        return page_not_found(request)
    return render(request, "shop/order_confirmation.html", {"order": order})


# ------------------------------------------------------------------ accounts
def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        auth_login(request, user)
        messages.success(request, f"Welcome to {get_site(request).store_name}, {user.first_name}.")
        nxt = request.POST.get("next", "")
        if nxt and url_has_allowed_host_and_scheme(nxt, {request.get_host()}):
            return redirect(nxt)
        return redirect("home")
    return render(request, "shop/register.html", {"form": form, "next": request.GET.get("next", "")})


@login_required
def profile(request):
    prof = get_profile(request.user)
    account_form = AccountForm(request.POST or None, instance=request.user, prefix="a")
    profile_form = ProfileForm(request.POST or None, instance=prof, prefix="p")
    if request.method == "POST" and account_form.is_valid() and profile_form.is_valid():
        account_form.save()
        profile_form.save()
        messages.success(request, "Your details have been updated.")
        return redirect("profile")
    return render(request, "shop/profile.html", {"account_form": account_form, "profile_form": profile_form})


@login_required
def order_history(request):
    orders = Order.objects.filter(user=request.user).prefetch_related("items")
    return render(request, "shop/order_history.html", {"orders": orders})


@login_required
def order_detail(request, number):
    order = get_object_or_404(Order.objects.prefetch_related("items", "events"), order_number=number, user=request.user)
    return render(request, "shop/order_detail.html", {"order": order})


@login_required
@require_POST
def order_cancel(request, number):
    order = get_object_or_404(Order, order_number=number, user=request.user)
    if order.can_cancel:
        order.cancel_and_restock("Cancelled by customer")
        messages.success(request, f"Order {order.order_number} has been cancelled.")
    else:
        messages.error(request, "This order can no longer be cancelled online. Please contact us.")
    return redirect("order_detail", number=number)


def track_order(request):
    order, form = None, TrackForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        order = (
            Order.objects.prefetch_related("items", "events")
            .filter(order_number__iexact=form.cleaned_data["order_number"].strip(),
                    email__iexact=form.cleaned_data["email"].strip())
            .first()
        )
        if order is None:
            messages.error(request, "We couldn't find an order with those details. Please check and try again.")
    return render(request, "shop/track_order.html", {"form": form, "order": order})


# ------------------------------------------------------------------ chatbot
@require_POST
def chatbot(request):
    now = time.time()
    recent = [t for t in request.session.get("chat_hits", []) if now - t < 60]
    if len(recent) >= 15:
        return JsonResponse({"reply": "You're typing faster than I can keep up. Give me a moment and try again.", "products": []}, status=429)
    recent.append(now)
    request.session["chat_hits"] = recent
    try:
        payload = json.loads(request.body.decode() or "{}")
    except ValueError:
        return JsonResponse({"reply": "Sorry, I didn't catch that.", "products": []}, status=400)
    message = str(payload.get("message", "")).strip()[:500]
    if not message:
        return JsonResponse({"reply": "Ask me anything about the boutique.", "products": []})
    return JsonResponse(chatbot_engine.reply(message, payload.get("history")))
