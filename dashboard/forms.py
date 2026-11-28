from django import forms

from shop.forms import BootstrapFormMixin
from shop.models import Banner, Category, Coupon, FAQ, Order, Product, Review, SiteSetting, Subscriber

MAX_IMAGE_MB = 5


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleImageField(forms.FileField):
    """Accepts several image uploads at once; each is validated as a real image."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("widget", MultipleFileInput(attrs={"multiple": True, "accept": "image/*"}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        if not data:
            return []
        files = data if isinstance(data, (list, tuple)) else [data]
        checker = forms.ImageField()
        cleaned = []
        for f in files:
            if f.size > MAX_IMAGE_MB * 1024 * 1024:
                raise forms.ValidationError(f"{f.name} is larger than {MAX_IMAGE_MB} MB.")
            cleaned.append(checker.clean(f))
        return cleaned


class DashboardForm(BootstrapFormMixin, forms.ModelForm):
    pass


class ProductForm(DashboardForm):
    new_images = MultipleImageField(
        required=False, label="Add photos", help_text="Select one or more JPG/PNG/WebP files (max 5 MB each). The first photo is the cover."
    )

    class Meta:
        model = Product
        fields = [
            "name", "category", "sku", "description", "price", "discount_price", "sizes", "colors",
            "stock", "low_stock_threshold", "is_new_arrival", "is_best_seller", "is_active",
        ]
        widgets = {"description": forms.Textarea(attrs={"rows": 6})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = Category.objects.order_by("name")
        self.fields["sku"].required = False

    def clean_sku(self):
        return self.cleaned_data.get("sku", "").strip().upper()


class CategoryForm(DashboardForm):
    class Meta:
        model = Category
        fields = ["name", "description", "image", "sort_order", "is_active"]


class CouponForm(DashboardForm):
    class Meta:
        model = Coupon
        fields = [
            "code", "description", "discount_type", "value", "max_discount", "min_order_amount",
            "valid_from", "valid_until", "usage_limit", "is_active",
        ]
        widgets = {
            "valid_from": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
            "valid_until": forms.DateTimeInput(attrs={"type": "datetime-local"}, format="%Y-%m-%dT%H:%M"),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ("valid_from", "valid_until"):
            self.fields[name].input_formats = ["%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"]

    def clean_code(self):
        code = self.cleaned_data["code"].strip().upper()
        clash = Coupon.objects.filter(code__iexact=code).exclude(pk=self.instance.pk)
        if clash.exists():
            raise forms.ValidationError("A coupon with this code already exists.")
        return code


class BannerForm(DashboardForm):
    class Meta:
        model = Banner
        fields = ["title", "subtitle", "image", "button_text", "link", "sort_order", "is_active"]


class FAQForm(DashboardForm):
    class Meta:
        model = FAQ
        fields = ["question", "answer", "sort_order", "is_active"]
        widgets = {"answer": forms.Textarea(attrs={"rows": 4})}


class SiteSettingForm(DashboardForm):
    class Meta:
        model = SiteSetting
        exclude = []
        widgets = {
            "address": forms.Textarea(attrs={"rows": 3}),
            "about_story": forms.Textarea(attrs={"rows": 8}),
        }


class OrderUpdateForm(BootstrapFormMixin, forms.Form):
    status = forms.ChoiceField(choices=Order.STATUS_CHOICES)
    note = forms.CharField(
        required=False, max_length=200, label="Note for the customer (optional)",
        widget=forms.TextInput(attrs={"placeholder": "e.g. Dispatched via Delhivery"}),
    )
    tracking_number = forms.CharField(required=False, max_length=60, label="Courier tracking number")
    is_paid = forms.BooleanField(required=False, label="Payment received")


class ReviewAdminForm(DashboardForm):
    class Meta:
        model = Review
        fields = ["is_approved", "title", "comment"]
        widgets = {"comment": forms.Textarea(attrs={"rows": 4})}


class SubscriberForm(DashboardForm):
    class Meta:
        model = Subscriber
        fields = ["email"]
