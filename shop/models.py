import secrets
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models, transaction
from django.db.models import F
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify


def unique_slug(instance, value):
    base = slugify(value)[:60] or "item"
    slug, n = base, 2
    Model = instance.__class__
    while Model.objects.filter(slug=slug).exclude(pk=instance.pk).exists():
        slug = f"{base}-{n}"
        n += 1
    return slug


def split_csv(value):
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def money_text(value):
    s = f"{Decimal(value):,.2f}"
    if s.endswith(".00"):
        s = s[:-3]
    return f"{settings.CURRENCY_SYMBOL}{s}"


# --------------------------------------------------------------------------
# Store-wide settings (one row, editable by the owner in the dashboard)
# --------------------------------------------------------------------------
class SiteSetting(models.Model):
    store_name = models.CharField(max_length=80, default="Blossom Boutique")
    tagline = models.CharField(max_length=160, default="Considered pieces for everyday occasions")
    announcement = models.CharField(
        max_length=160, blank=True, help_text="Shown in the thin bar above the header. Leave empty to hide."
    )
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    address = models.TextField(blank=True)
    opening_hours = models.CharField(max_length=120, blank=True)
    instagram_url = models.URLField(blank=True)
    shipping_fee = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("80"))
    free_shipping_above = models.DecimalField(
        max_digits=10, decimal_places=2, default=Decimal("1999"), help_text="Set 0 to never offer free shipping."
    )
    upi_id = models.CharField("UPI ID", max_length=60, blank=True, help_text="Shown to customers who choose UPI.")
    about_story = models.TextField(blank=True, help_text="Shown on the About page. Separate paragraphs with a blank line.")
    owner_name = models.CharField(max_length=80, blank=True)

    class Meta:
        verbose_name = "Store settings"
        verbose_name_plural = "Store settings"

    def __str__(self):
        return self.store_name

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


# --------------------------------------------------------------------------
# Catalogue
# --------------------------------------------------------------------------
class Category(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=90, unique=True, blank=True)
    description = models.CharField(max_length=200, blank=True)
    image = models.ImageField(upload_to="categories/", blank=True)
    sort_order = models.PositiveIntegerField(default=0, help_text="Lower numbers appear first.")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(self, self.name)
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("category", args=[self.slug])


class ProductQuerySet(models.QuerySet):
    def active(self):
        return self.filter(is_active=True, category__is_active=True)


class Product(models.Model):
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    name = models.CharField(max_length=140)
    slug = models.SlugField(max_length=160, unique=True, blank=True)
    sku = models.CharField("SKU", max_length=40, unique=True, blank=True, help_text="Leave blank to generate one.")
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    discount_price = models.DecimalField(
        "Sale price", max_digits=10, decimal_places=2, null=True, blank=True,
        help_text="Optional. Must be lower than the regular price.",
    )
    sizes = models.CharField(max_length=120, blank=True, help_text="Comma separated, e.g. XS, S, M, L, XL. Leave empty if not applicable.")
    colors = models.CharField(max_length=160, blank=True, help_text="Comma separated, e.g. Blush, Ivory, Cocoa.")
    stock = models.PositiveIntegerField(default=0)
    low_stock_threshold = models.PositiveIntegerField(default=5, help_text="Warn me when stock falls to this number.")
    is_new_arrival = models.BooleanField("New arrival", default=False)
    is_best_seller = models.BooleanField("Best seller", default=False)
    is_active = models.BooleanField("Visible in shop", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    def clean(self):
        if self.discount_price is not None and self.price is not None and self.discount_price >= self.price:
            raise ValidationError({"discount_price": "Sale price must be lower than the regular price."})

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(self, self.name)
        if not self.sku:
            while True:
                candidate = "BB-" + secrets.token_hex(3).upper()
                if not Product.objects.filter(sku=candidate).exists():
                    self.sku = candidate
                    break
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("product_detail", args=[self.slug])

    # -- pricing
    @property
    def on_sale(self):
        return bool(self.discount_price) and self.discount_price < self.price

    @property
    def current_price(self):
        return self.discount_price if self.on_sale else self.price

    @property
    def discount_percent(self):
        if not self.on_sale:
            return 0
        return int(round((1 - self.discount_price / self.price) * 100))

    # -- variants
    @property
    def size_list(self):
        return split_csv(self.sizes)

    @property
    def color_list(self):
        return split_csv(self.colors)

    # -- stock
    @property
    def in_stock(self):
        return self.stock > 0

    @property
    def is_low_stock(self):
        return 0 < self.stock <= self.low_stock_threshold

    @property
    def availability(self):
        if self.stock <= 0:
            return "Sold out"
        if self.is_low_stock:
            return f"Only {self.stock} left"
        return "In stock"

    def rating_data(self):
        from django.db.models import Avg, Count

        return self.reviews.filter(is_approved=True).aggregate(avg=Avg("rating"), n=Count("id"))

    # -- images (use prefetch_related("images") in list views)
    @property
    def image_list(self):
        return list(self.images.all())

    @property
    def primary_image(self):
        imgs = self.image_list
        return imgs[0] if imgs else None

    @property
    def hover_image(self):
        imgs = self.image_list
        return imgs[1] if len(imgs) > 1 else None


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="products/")
    alt_text = models.CharField(max_length=140, blank=True)
    sort_order = models.IntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"{self.product.name} image {self.pk}"


# --------------------------------------------------------------------------
# Customers
# --------------------------------------------------------------------------
class UserProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    phone = models.CharField(max_length=20, blank=True)
    address = models.TextField(blank=True)
    city = models.CharField(max_length=80, blank=True)
    state = models.CharField(max_length=80, blank=True)
    pincode = models.CharField(max_length=10, blank=True)

    def __str__(self):
        return f"Profile of {self.user}"


def get_profile(user):
    return UserProfile.objects.get_or_create(user=user)[0]


class Wishlist(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="wishlist_items")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="wishlisted_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "product")
        ordering = ["-created_at"]


# --------------------------------------------------------------------------
# Coupons
# --------------------------------------------------------------------------
class Coupon(models.Model):
    PERCENT, FIXED = "percent", "fixed"
    TYPE_CHOICES = [(PERCENT, "Percentage off"), (FIXED, "Fixed amount off")]

    code = models.CharField(max_length=30, unique=True, help_text="Customers type this at checkout. Not case sensitive.")
    description = models.CharField(max_length=140, blank=True)
    discount_type = models.CharField(max_length=10, choices=TYPE_CHOICES, default=PERCENT)
    value = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    max_discount = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True, help_text="Cap for percentage coupons (optional)."
    )
    min_order_amount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    valid_from = models.DateTimeField(null=True, blank=True)
    valid_until = models.DateTimeField(null=True, blank=True)
    usage_limit = models.PositiveIntegerField(null=True, blank=True, help_text="Total uses allowed. Empty = unlimited.")
    used_count = models.PositiveIntegerField(default=0, editable=False)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return self.code

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)

    def clean(self):
        if self.discount_type == self.PERCENT and self.value is not None and self.value > 100:
            raise ValidationError({"value": "A percentage cannot be more than 100."})

    @property
    def label(self):
        if self.discount_type == self.PERCENT:
            return f"{self.value.normalize():f}% off"
        return f"{money_text(self.value)} off"

    def validate_coupon(self, subtotal):
        """Return an error message, or None if the coupon can be used."""
        now = timezone.now()
        if not self.is_active:
            return "This code is not active."
        if self.valid_from and now < self.valid_from:
            return "This code is not valid yet."
        if self.valid_until and now > self.valid_until:
            return "This code has expired."
        if self.usage_limit and self.used_count >= self.usage_limit:
            return "This code has reached its usage limit."
        if subtotal < self.min_order_amount:
            return f"This code needs a minimum order of {money_text(self.min_order_amount)}."
        return None

    def discount_for(self, subtotal):
        if self.discount_type == self.PERCENT:
            amount = subtotal * self.value / Decimal("100")
            if self.max_discount:
                amount = min(amount, self.max_discount)
        else:
            amount = self.value
        return min(amount, subtotal).quantize(Decimal("0.01"))


# --------------------------------------------------------------------------
# Content the owner edits without code
# --------------------------------------------------------------------------
class Banner(models.Model):
    title = models.CharField(max_length=100)
    subtitle = models.CharField(max_length=200, blank=True)
    image = models.ImageField(upload_to="banners/", blank=True)
    button_text = models.CharField(max_length=40, blank=True, default="Shop now")
    link = models.CharField(max_length=200, blank=True, default="/shop/", help_text="e.g. /shop/ or /new-arrivals/")
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return self.title


class FAQ(models.Model):
    question = models.CharField(max_length=200)
    answer = models.TextField()
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "id"]
        verbose_name = "FAQ"
        verbose_name_plural = "FAQs"

    def __str__(self):
        return self.question


class ContactEnquiry(models.Model):
    name = models.CharField(max_length=100)
    email = models.EmailField()
    phone = models.CharField(max_length=20, blank=True)
    subject = models.CharField(max_length=140)
    message = models.TextField()
    is_resolved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["is_resolved", "-created_at"]
        verbose_name_plural = "contact enquiries"

    def __str__(self):
        return f"{self.subject} - {self.name}"


# --------------------------------------------------------------------------
# Orders
# --------------------------------------------------------------------------
class Order(models.Model):
    PENDING, CONFIRMED, SHIPPED, OUT_FOR_DELIVERY, DELIVERED, CANCELLED = (
        "pending", "confirmed", "shipped", "out_for_delivery", "delivered", "cancelled",
    )
    STATUS_CHOICES = [
        (PENDING, "Order placed"),
        (CONFIRMED, "Confirmed"),
        (SHIPPED, "Shipped"),
        (OUT_FOR_DELIVERY, "Out for delivery"),
        (DELIVERED, "Delivered"),
        (CANCELLED, "Cancelled"),
    ]
    FLOW = [PENDING, CONFIRMED, SHIPPED, OUT_FOR_DELIVERY, DELIVERED]
    PAYMENT_CHOICES = [("cod", "Cash on delivery"), ("upi", "UPI / bank transfer")]

    order_number = models.CharField(max_length=24, unique=True, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="orders")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=PENDING)
    full_name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=20)
    address = models.TextField()
    city = models.CharField(max_length=80)
    state = models.CharField(max_length=80)
    pincode = models.CharField(max_length=10)
    notes = models.TextField(blank=True)
    payment_method = models.CharField(max_length=10, choices=PAYMENT_CHOICES, default="cod")
    is_paid = models.BooleanField(default=False)
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    shipping = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0"))
    total = models.DecimalField(max_digits=10, decimal_places=2)
    coupon_code = models.CharField(max_length=30, blank=True)
    tracking_number = models.CharField(max_length=60, blank=True, help_text="Courier tracking / AWB number")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.order_number

    def save(self, *args, **kwargs):
        if not self.order_number:
            while True:
                candidate = "BB-" + timezone.localdate().strftime("%y%m%d") + "-" + f"{secrets.randbelow(10000):04d}"
                if not Order.objects.filter(order_number=candidate).exists():
                    self.order_number = candidate
                    break
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("order_detail", args=[self.order_number])

    @property
    def can_cancel(self):
        return self.status == self.PENDING

    @property
    def item_count(self):
        return sum(i.quantity for i in self.items.all())

    def timeline(self):
        if self.status == self.CANCELLED:
            return []
        labels = dict(self.STATUS_CHOICES)
        idx = self.FLOW.index(self.status)
        return [
            {"code": c, "label": labels[c], "done": i <= idx, "current": i == idx}
            for i, c in enumerate(self.FLOW)
        ]

    def add_event(self, status, note=""):
        return OrderEvent.objects.create(order=self, status=status, note=note)

    @transaction.atomic
    def cancel_and_restock(self, note="Order cancelled"):
        if self.status == self.CANCELLED:
            return
        for item in self.items.select_related("product"):
            if item.product_id:
                Product.objects.filter(pk=item.product_id).update(stock=F("stock") + item.quantity)
        self.status = self.CANCELLED
        self.save(update_fields=["status", "updated_at"])
        self.add_event(self.CANCELLED, note)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, blank=True)
    name = models.CharField(max_length=140)
    sku = models.CharField(max_length=40, blank=True)
    size = models.CharField(max_length=20, blank=True)
    color = models.CharField(max_length=40, blank=True)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1), MaxValueValidator(99)])

    @property
    def line_total(self):
        return self.unit_price * self.quantity

    def __str__(self):
        return f"{self.quantity} x {self.name}"


class OrderEvent(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="events")
    status = models.CharField(max_length=20, choices=Order.STATUS_CHOICES)
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


# --------------------------------------------------------------------------
# Reviews & newsletter
# --------------------------------------------------------------------------
class Review(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="reviews")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviews")
    name = models.CharField(max_length=80)
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    title = models.CharField(max_length=100, blank=True)
    comment = models.TextField()
    verified = models.BooleanField("Verified buyer", default=False)
    is_approved = models.BooleanField("Showing", default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["product", "user"], name="one_review_per_user_product")]

    def __str__(self):
        return f"{self.product.name} - {self.rating} stars by {self.name}"


class Subscriber(models.Model):
    email = models.EmailField(unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.email
