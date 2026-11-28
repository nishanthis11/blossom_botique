"""Fill a fresh database with sample content so the shop and dashboard look alive.

    python manage.py seed_demo                       # categories, products, banners, coupons, FAQs, owner login
    python manage.py seed_demo --demo-orders         # plus a demo customer and sample orders
    python manage.py seed_demo --owner-password XYZ  # choose the owner password

Product photos are generated placeholder cards in the brand colours. The owner
replaces them with real photography from Dashboard > Products.
"""
import io
import random
import secrets
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from shop.illustrations import banner_image, product_image
from shop.models import (
    Review, Subscriber, Banner, Category, Coupon, FAQ, Order, OrderItem, Product, ProductImage, SiteSetting, UserProfile,
)

TONES = {
    "Blush": "#EBC7C3", "Ivory": "#F3EBE0", "Cocoa": "#8A6A5C", "Sage": "#C9D1BF", "Rose": "#D9A5A5",
    "Cream": "#F6EFE4", "Mocha": "#A98C7D", "Dusty Blue": "#B9C6D1", "Black": "#5A4B46", "Gold": "#D8C39A",
    "Lilac": "#D6C8DD", "Peach": "#F2CBB5",
}

CATEGORIES = [
    ("Dresses", "Easy silhouettes for dinners, weddings and weekends."),
    ("Tops & Blouses", "Soft fabrics that go with everything."),
    ("Co-ords", "Matching sets, effortlessly put together."),
    ("Kurtas & Ethnic", "Everyday and festive wear, simply cut."),
    ("Accessories", "The small finishing touches."),
]

# name, category, price, sale, sizes, colors, stock, new, best, description
PRODUCTS = [
    ("Rosewater Midi Dress", "Dresses", 3499, 2799, "XS, S, M, L, XL", "Blush, Sage", 14, True, True, "A fluid midi dress in soft crepe with a gently gathered waist and flutter sleeves.\n\nPart-lined. Model is 5'6\" and wears size S."),
    ("Cedar Wrap Dress", "Dresses", 3999, None, "S, M, L, XL", "Cocoa, Black", 9, True, False, "A wrap-front dress that moves well and flatters every shape. Tie closure at the waist."),
    ("Ivory Linen Shirt Dress", "Dresses", 3299, None, "XS, S, M, L", "Ivory, Cream", 3, False, True, "Breathable linen blend, button-through, with a tie belt. Wash cool and line dry."),
    ("Petal Puff-Sleeve Blouse", "Tops & Blouses", 1599, 1299, "XS, S, M, L, XL", "Blush, Ivory, Lilac", 22, True, True, "A lightweight blouse with puffed sleeves and a keyhole back button."),
    ("Maple Ribbed Knit Top", "Tops & Blouses", 1299, None, "S, M, L", "Cocoa, Cream", 18, False, False, "Soft ribbed knit with a square neckline. Pairs well with high-waisted trousers."),
    ("Pearl Button Cami", "Tops & Blouses", 1099, None, "XS, S, M, L", "Ivory, Rose", 0, False, False, "A satin-finish cami with small pearl buttons. Currently sold out; back soon."),
    ("Sorbet Linen Co-ord Set", "Co-ords", 4599, 3899, "XS, S, M, L, XL", "Peach, Sage", 11, True, True, "Relaxed shirt and wide-leg trousers in washed linen. Wear together or apart."),
    ("Fawn Pleated Co-ord", "Co-ords", 4999, None, "S, M, L", "Mocha, Cream", 6, True, False, "A pleated top and skirt set with a satin sheen and an elasticated back waist."),
    ("Jasmine Block-Print Kurta", "Kurtas & Ethnic", 2299, None, "S, M, L, XL, XXL", "Ivory, Dusty Blue", 16, False, True, "Hand block-printed cotton kurta with a straight cut and side slits."),
    ("Marigold Anarkali Kurta", "Kurtas & Ethnic", 3799, 3199, "S, M, L, XL", "Gold, Rose", 8, False, True, "A flared cotton-silk anarkali with delicate gota trim at the neckline."),
    ("Chanderi Palazzo Set", "Kurtas & Ethnic", 4299, None, "S, M, L, XL", "Lilac, Cream", 4, True, False, "Kurta and palazzo pair in a light chanderi weave. Dupatta sold separately."),
    ("Mulberry Silk Scarf", "Accessories", 1499, None, "", "Rose, Ivory, Dusty Blue", 25, False, False, "A square scarf in a soft silk blend. Wear it at the neck, in the hair, or on a bag."),
    ("Woven Straw Tote", "Accessories", 1899, 1599, "", "Cream, Mocha", 12, True, False, "A roomy hand-woven tote with a cotton lining and an inner zip pocket."),
    ("Pearl Drop Earrings", "Accessories", 699, None, "", "Ivory, Gold", 2, False, True, "Lightweight drops with freshwater-style pearls on gold-tone hooks."),
]

FAQS = [
    ("How long does delivery take?", "Orders are usually packed within 1-2 working days and reach most cities in 3-7 working days. You can follow every step on the Track Order page. (Edit this answer in the dashboard to match your real timelines.)"),
    ("What are the shipping charges?", "A flat shipping fee applies to each order, and shipping is free above the amount shown in the cart. The exact figures are set in Store settings."),
    ("Do you offer cash on delivery?", "Yes. You can choose cash on delivery or UPI / bank transfer at checkout."),
    ("How do I choose my size?", "Each piece lists its available sizes. If you're between sizes or unsure, message us from the Contact page with your usual size and we'll help."),
    ("Can I return or exchange an item?", "Please contact us soon after your order arrives and we will help with an exchange. (Edit this answer in the dashboard to describe your own return policy.)"),
    ("Can I cancel my order?", "You can cancel an order yourself from Order History while it is still in the 'Order placed' stage. After that, please contact us."),
    ("How do I use a coupon?", "Type the code into the coupon box in your cart and press Apply. The cart tells you if a minimum order or expiry date applies."),
]


BG_TONES = ["#F3EBE0", "#F4DCD8", "#F6EFE4", "#EBD3CE"]
CATEGORY_SAMPLES = {
    "Dresses": ("Midi Dress", "#D9A5A5"), "Tops & Blouses": ("Blouse", "#F3EBE0"), "Co-ords": ("Co-ord Set", "#C9D1BF"),
    "Kurtas & Ethnic": ("Block-Print Kurta", "#B9C6D1"), "Accessories": ("Silk Scarf", "#D9A5A5"),
}
BANNER_SETS = [
    ("#F4DCD8", [("dress", "#D9A5A5", 0.8, -30, 150), ("kurta", "#B9C6D1", 0.8, 380, 230)]),
    ("#F3EBE0", [("coord", "#F2CBB5", 0.8, 20, 130), ("tote", "#C9A97A", 0.5, 540, 560), ("earrings", "#EBC7C3", 0.5, 560, 130)]),
]


class Command(BaseCommand):
    help = "Create sample categories, products, banners, coupons, FAQs and an owner login."

    def add_arguments(self, parser):
        parser.add_argument("--owner-username", default="owner")
        parser.add_argument("--owner-password", default="")
        parser.add_argument("--demo-orders", action="store_true", help="Also create a demo customer with sample orders.")

    @transaction.atomic
    def handle(self, *args, **opts):
        User = get_user_model()
        random.seed(7)

        # ---- store settings (only fill blanks, never overwrite the owner's edits)
        site = SiteSetting.load()
        defaults = {
            "announcement": "Free shipping above \u20b91,999  \u00b7  Cash on delivery available",
            "email": "hello@blossomboutique.example",
            "phone": "+91 90000 00000",
            "address": "12 Rose Lane, Your City, India",
            "opening_hours": "Mon-Sat, 10:30 am to 7:30 pm",
            "owner_name": "The Blossom team",
            "about_story": (
                "Blossom Boutique began with a simple idea: clothes should feel as good as they look, and shopping for them should feel personal.\n\n"
                "We choose a small number of pieces each season, in soft fabrics and easy shapes, so you can build a wardrobe that works every day.\n\n"
                "(Sample text. Replace this with your own story in Dashboard > Store settings.)"
            ),
        }
        for field, value in defaults.items():
            if not getattr(site, field):
                setattr(site, field, value)
        site.save()

        # ---- categories
        cats = {}
        for order, (name, desc) in enumerate(CATEGORIES):
            cat, created = Category.objects.get_or_create(name=name, defaults={"description": desc, "sort_order": order})
            if created or not cat.image:
                sample, col = CATEGORY_SAMPLES[name]
                cat.image.save(f"cat-{cat.slug}.jpg", ContentFile(product_image(sample, col, BG_TONES[order % 4])), save=True)
            cats[name] = cat

        # ---- products
        made = 0
        for idx, (name, cat_name, price, sale, sizes, colors, stock, new, best, desc) in enumerate(PRODUCTS):
            product, created = Product.objects.get_or_create(
                name=name,
                defaults={
                    "category": cats[cat_name], "price": Decimal(price),
                    "discount_price": Decimal(sale) if sale else None,
                    "sizes": sizes, "colors": colors, "stock": stock, "is_new_arrival": new,
                    "is_best_seller": best, "description": desc,
                },
            )
            if created or not product.images.exists():
                tones = [TONES[c.strip()] for c in colors.split(",")]
                for i in range(2):
                    tone = tones[i % len(tones)]
                    ProductImage.objects.create(
                        product=product, alt_text=name, sort_order=i,
                        image=ContentFile(product_image(name, tone, BG_TONES[(idx + i) % 4], variant=i), name=f"{product.slug}-{i + 1}.jpg"),
                    )
            made += int(created)

        # ---- banners
        if not Banner.objects.exists():
            for i, (title, sub, link, btn) in enumerate([
                ("Soft pieces for the season ahead", "New arrivals in blush, ivory and sage. Easy, wearable and made to last.", "/new-arrivals/", "Shop new arrivals"),
                ("The pieces you keep reaching for", "Our best sellers, back in stock.", "/best-sellers/", "See best sellers"),
            ]):
                bg, pieces = BANNER_SETS[i]
                b = Banner(title=title, subtitle=sub, link=link, button_text=btn, sort_order=i)
                b.image.save(f"banner-{i + 1}.jpg", ContentFile(banner_image(bg, pieces)), save=True)

        # ---- coupons
        Coupon.objects.get_or_create(code="WELCOME10", defaults={"description": "10% off your first order", "discount_type": "percent", "value": Decimal("10"), "max_discount": Decimal("500")})
        Coupon.objects.get_or_create(code="BLOSSOM300", defaults={"description": "\u20b9300 off orders above \u20b92,999", "discount_type": "fixed", "value": Decimal("300"), "min_order_amount": Decimal("2999")})

        # ---- FAQs
        if not FAQ.objects.exists():
            for i, (q, a) in enumerate(FAQS):
                FAQ.objects.create(question=q, answer=a, sort_order=i)

        # ---- owner login
        owner = User.objects.filter(username=opts["owner_username"]).first()
        password = None
        if owner is None:
            password = opts["owner_password"] or secrets.token_urlsafe(9)
            owner = User.objects.create_user(
                username=opts["owner_username"], password=password, email=site.email, first_name="Owner",
                is_staff=True, is_superuser=True,
            )
        elif opts["owner_password"]:
            owner.set_password(opts["owner_password"])
            owner.is_staff = owner.is_superuser = True
            owner.save()
            password = opts["owner_password"]

        if opts["demo_orders"]:
            self._demo_orders(User)

        self.stdout.write(self.style.SUCCESS(f"Seeded {made} new products."))
        if password:
            self.stdout.write(self.style.WARNING(
                f"\nOwner login  ->  username: {opts['owner_username']}   password: {password}\n"
                "Sign in at /owner/ and change this password (or create your own owner with `createsuperuser`).\n"
            ))

    def _demo_orders(self, User):
        if Order.objects.exists():
            return
        cust, created = User.objects.get_or_create(
            username="demo@example.com",
            defaults={"email": "demo@example.com", "first_name": "Demo", "last_name": "Customer"},
        )
        if created:
            cust.set_password("demo-customer-123")
            cust.save()
            UserProfile.objects.create(user=cust, phone="9000000000", address="42 Garden Road", city="Pune", state="Maharashtra", pincode="411001")
        products = list(Product.objects.filter(stock__gt=0))
        statuses = ["delivered"] * 5 + ["shipped", "out_for_delivery", "confirmed", "pending", "pending", "cancelled"]
        now = timezone.now()
        for i, status in enumerate(statuses):
            when = now - timedelta(days=max(0, 19 - i * 2), hours=random.randint(0, 8))
            picks = random.sample(products, random.randint(1, 3))
            lines = [(p, random.randint(1, 2)) for p in picks]
            subtotal = sum((p.current_price * q for p, q in lines), Decimal("0"))
            shipping = Decimal("0") if subtotal >= 1999 else Decimal("80")
            order = Order.objects.create(
                user=cust, status=status, full_name="Demo Customer", email=cust.email, phone="9000000000",
                address="42 Garden Road", city="Pune", state="Maharashtra", pincode="411001",
                payment_method=random.choice(["cod", "upi"]), is_paid=status == "delivered",
                subtotal=subtotal, shipping=shipping, total=subtotal + shipping,
                tracking_number="DLV" + str(random.randint(10**8, 10**9 - 1)) if status in ("shipped", "out_for_delivery", "delivered") else "",
            )
            Order.objects.filter(pk=order.pk).update(created_at=when)
            for p, q in lines:
                OrderItem.objects.create(
                    order=order, product=p, name=p.name, sku=p.sku, unit_price=p.current_price, quantity=q,
                    size=(p.size_list or [""])[0], color=(p.color_list or [""])[0],
                )
            flow = Order.FLOW[: Order.FLOW.index(status) + 1] if status != "cancelled" else ["pending", "cancelled"]
            notes = {"pending": "We've received your order.", "confirmed": "Your order is confirmed.", "shipped": "Handed to the courier.",
                     "out_for_delivery": "Out for delivery today.", "delivered": "Delivered. Enjoy!", "cancelled": "Cancelled by customer"}
            for step_i, step in enumerate(flow):
                ev = order.add_event(step, notes[step])
                type(ev).objects.filter(pk=ev.pk).update(created_at=when + timedelta(hours=step_i * 9))
        from shop.models import ContactEnquiry

        reviews = [
            ("Rosewater Midi Dress", 5, "Exactly what I wanted", "The fabric falls beautifully and the colour is true to the photos. I got compliments all evening."),
            ("Petal Puff-Sleeve Blouse", 5, "My new favourite", "Light, comfortable and the sleeves are lovely. Fits true to size."),
            ("Jasmine Block-Print Kurta", 4, "Soft cotton, lovely print", "Very comfortable for long days. I would size up if you like a relaxed fit."),
            ("Sorbet Linen Co-ord Set", 5, "Worth every rupee", "Wore it as a set and also separately. The linen is breathable and feels premium."),
            ("Woven Straw Tote", 4, "Roomy and pretty", "Fits my laptop and lunch easily. The lining is a nice touch."),
        ]
        reviewers = ["Ananya", "Meera", "Priya", "Kavya", "Ishita"]
        for n, (pname, rating, title, text) in enumerate(reviews):
            prod = Product.objects.filter(name=pname).first()
            if not prod:
                continue
            ruser, _ = User.objects.get_or_create(username=f"reviewer{n}@example.com", defaults={"email": f"reviewer{n}@example.com", "first_name": reviewers[n]})
            Review.objects.get_or_create(product=prod, user=ruser, defaults={"name": reviewers[n], "rating": rating, "title": title, "comment": text, "verified": True})
        for mail in ("ananya@example.com", "meera@example.com", "priya@example.com"):
            Subscriber.objects.get_or_create(email=mail)

        ContactEnquiry.objects.create(name="Ananya", email="ananya@example.com", subject="Size help for the wrap dress", message="Hi! I'm usually between M and L. Which size would you suggest for the Cedar Wrap Dress?")
