from datetime import timedelta
from decimal import Decimal
from functools import wraps

from django.contrib import messages
from django.contrib.auth import get_user_model, login as auth_login, logout as auth_logout
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F, Max, Min, ProtectedError, Q, Sum
from django.db.models.functions import TruncDate
import csv

from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from shop.context_processors import get_site
from shop.models import (
    Banner, Category, ContactEnquiry, Coupon, FAQ, Order, OrderItem, Product, ProductImage, Review, SiteSetting,
    Subscriber,
)

from .forms import (
    BannerForm, CategoryForm, CouponForm, FAQForm, OrderUpdateForm, ProductForm, ReviewAdminForm, SiteSettingForm,
    SubscriberForm,
)

User = get_user_model()


# ------------------------------------------------------------------ access control
def owner_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect(f"{reverse('dashboard:login')}?next={request.path}")
        if not request.user.is_staff:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper


def owner_login(request):
    if request.user.is_authenticated and request.user.is_staff:
        return redirect("dashboard:index")
    form = AuthenticationForm(request, data=request.POST or None)
    form.fields["username"].label = "Username or email"
    for f in form.fields.values():
        f.widget.attrs["class"] = "form-control"
    if request.method == "POST" and form.is_valid():
        user = form.get_user()
        if not user.is_staff:
            messages.error(request, "This area is only for the shop owner.")
        else:
            auth_login(request, user)
            nxt = request.POST.get("next", "")
            if nxt and url_has_allowed_host_and_scheme(nxt, {request.get_host()}):
                return redirect(nxt)
            return redirect("dashboard:index")
    return render(request, "dashboard/login.html", {"form": form, "next": request.GET.get("next", "")})


@require_POST
def owner_logout(request):
    auth_logout(request)
    return redirect("dashboard:login")


def _page(request, qs, per_page=15):
    return Paginator(qs, per_page).get_page(request.GET.get("page"))


def _qs_without_page(request):
    params = request.GET.copy()
    params.pop("page", None)
    return params.urlencode()


# ------------------------------------------------------------------ overview
@owner_required
def index(request):
    today = timezone.localdate()
    live_orders = Order.objects.exclude(status=Order.CANCELLED)
    month_start = today.replace(day=1)

    revenue = live_orders.aggregate(s=Sum("total"))["s"] or Decimal("0")
    month_revenue = live_orders.filter(created_at__date__gte=month_start).aggregate(s=Sum("total"))["s"] or Decimal("0")

    # Sales for the last 14 days, as simple bars.
    start = today - timedelta(days=13)
    daily = {
        row["d"]: row
        for row in live_orders.filter(created_at__date__gte=start)
        .annotate(d=TruncDate("created_at"))
        .values("d")
        .annotate(total=Sum("total"), n=Count("id"))
    }
    series = []
    for i in range(14):
        day = start + timedelta(days=i)
        row = daily.get(day)
        series.append({"day": day, "total": row["total"] if row else Decimal("0"), "n": row["n"] if row else 0})
    peak = max((s["total"] for s in series), default=Decimal("0")) or Decimal("1")
    for s in series:
        s["pct"] = max(2, int(s["total"] / peak * 100)) if s["total"] else 0

    top_products = (
        OrderItem.objects.exclude(order__status=Order.CANCELLED)
        .values("name").annotate(sold=Sum("quantity"), earned=Sum(F("unit_price") * F("quantity")))
        .order_by("-sold")[:5]
    )
    status_counts = {row["status"]: row["n"] for row in Order.objects.values("status").annotate(n=Count("id"))}

    ctx = {
        "total_products": Product.objects.count(),
        "active_products": Product.objects.filter(is_active=True).count(),
        "total_orders": Order.objects.count(),
        "pending_orders": status_counts.get(Order.PENDING, 0),
        "customers": User.objects.filter(is_staff=False).count(),
        "revenue": revenue,
        "month_revenue": month_revenue,
        "series": series,
        "series_total": sum((s["total"] for s in series), Decimal("0")),
        "recent_orders": Order.objects.select_related("user")[:8],
        "low_stock": Product.objects.filter(is_active=True, stock__lte=F("low_stock_threshold")).select_related("category").order_by("stock")[:8],
        "open_enquiries": ContactEnquiry.objects.filter(is_resolved=False).count(),
        "top_products": top_products,
        "status_counts": [(label, status_counts.get(code, 0), code) for code, label in Order.STATUS_CHOICES],
    }
    return render(request, "dashboard/index.html", ctx)


# ------------------------------------------------------------------ products
@owner_required
def product_list(request):
    qs = Product.objects.select_related("category").prefetch_related("images")
    g = request.GET
    q = g.get("q", "").strip()
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(sku__icontains=q))
    if g.get("category"):
        qs = qs.filter(category_id=g.get("category") if g.get("category").isdigit() else 0)
    status = g.get("status", "")
    if status == "active":
        qs = qs.filter(is_active=True)
    elif status == "inactive":
        qs = qs.filter(is_active=False)
    stock = g.get("stock", "")
    if stock == "low":
        qs = qs.filter(stock__gt=0, stock__lte=F("low_stock_threshold"))
    elif stock == "out":
        qs = qs.filter(stock=0)
    page = _page(request, qs.order_by("-created_at"))
    return render(
        request, "dashboard/product_list.html",
        {"page_obj": page, "products": page.object_list, "categories": Category.objects.all(),
         "cur": {"q": q, "category": g.get("category", ""), "status": status, "stock": stock},
         "qs": _qs_without_page(request)},
    )


@owner_required
def product_edit(request, pk=None):
    product = get_object_or_404(Product, pk=pk) if pk else None
    if not Category.objects.exists():
        messages.info(request, "Create a category first, then you can add products.")
        return redirect("dashboard:crud_create", key="categories")
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            product = form.save()
            images = product.images
            # remove selected photos
            to_delete = [int(i) for i in request.POST.getlist("delete_images") if i.isdigit()]
            if to_delete:
                for img in images.filter(pk__in=to_delete):
                    img.image.delete(save=False)
                    img.delete()
            # append new photos
            next_order = (images.aggregate(m=Max("sort_order"))["m"] or 0) + 1
            for offset, f in enumerate(form.cleaned_data["new_images"]):
                ProductImage.objects.create(product=product, image=f, alt_text=product.name, sort_order=next_order + offset)
            # choose cover photo
            cover = request.POST.get("cover")
            if cover and cover.isdigit() and images.filter(pk=int(cover)).exists():
                lowest = images.exclude(pk=int(cover)).aggregate(m=Min("sort_order"))["m"]
                images.filter(pk=int(cover)).update(sort_order=(lowest if lowest is not None else 1) - 1)
        messages.success(request, f"Saved {product.name}.")
        return redirect("dashboard:product_edit", pk=product.pk)
    return render(
        request, "dashboard/product_form.html",
        {"form": form, "product": product, "images": product.images.all() if product else []},
    )


@owner_required
@require_POST
def product_toggle(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.is_active = not product.is_active
    product.save(update_fields=["is_active", "updated_at"])
    messages.success(request, f"{product.name} is now {'visible' if product.is_active else 'hidden'}.")
    return redirect(request.POST.get("next") if url_has_allowed_host_and_scheme(request.POST.get("next", ""), {request.get_host()}) else "dashboard:product_list")


@owner_required
@require_POST
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    name = product.name
    for img in product.images.all():
        img.image.delete(save=False)
    product.delete()  # past orders keep their own copy of name/price
    messages.success(request, f"Deleted {name}.")
    return redirect("dashboard:product_list")


# ------------------------------------------------------------------ orders
@owner_required
def order_list(request):
    qs = Order.objects.select_related("user").prefetch_related("items")
    g = request.GET
    q = g.get("q", "").strip()
    if q:
        qs = qs.filter(Q(order_number__icontains=q) | Q(full_name__icontains=q) | Q(email__icontains=q) | Q(phone__icontains=q))
    status = g.get("status", "")
    if status in dict(Order.STATUS_CHOICES):
        qs = qs.filter(status=status)
    page = _page(request, qs)
    return render(
        request, "dashboard/order_list.html",
        {"page_obj": page, "orders": page.object_list, "statuses": Order.STATUS_CHOICES,
         "cur": {"q": q, "status": status}, "qs": _qs_without_page(request)},
    )


@owner_required
def order_detail(request, pk):
    order = get_object_or_404(Order.objects.select_related("user").prefetch_related("items", "events"), pk=pk)
    locked = order.status == Order.CANCELLED
    initial = {"status": order.status, "tracking_number": order.tracking_number, "is_paid": order.is_paid}
    form = OrderUpdateForm(request.POST or None, initial=initial)
    if locked:
        form.fields["status"].disabled = True
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        new_status = d["status"]
        with transaction.atomic():
            order.tracking_number = d["tracking_number"]
            order.is_paid = d["is_paid"]
            if not locked and new_status == Order.CANCELLED:
                order.save(update_fields=["tracking_number", "is_paid", "updated_at"])
                order.cancel_and_restock(d["note"] or "Cancelled by the shop")
            elif not locked and new_status != order.status:
                order.status = new_status
                order.save(update_fields=["status", "tracking_number", "is_paid", "updated_at"])
                order.add_event(new_status, d["note"])
            else:
                order.save(update_fields=["tracking_number", "is_paid", "updated_at"])
                if d["note"]:
                    order.add_event(order.status, d["note"])
        messages.success(request, "Order updated.")
        return redirect("dashboard:order_detail", pk=order.pk)
    return render(request, "dashboard/order_detail.html", {"order": order, "form": form, "locked": locked})


# ------------------------------------------------------------------ customers
@owner_required
def customer_list(request):
    qs = (
        User.objects.filter(is_staff=False)
        .annotate(
            order_count=Count("orders", distinct=True),
            spent=Sum("orders__total", filter=~Q(orders__status=Order.CANCELLED)),
        )
        .order_by("-date_joined")
    )
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(email__icontains=q))
    page = _page(request, qs)
    return render(request, "dashboard/customer_list.html", {"page_obj": page, "customers": page.object_list, "q": q, "qs": _qs_without_page(request)})


@owner_required
def customer_detail(request, pk):
    customer = get_object_or_404(User, pk=pk, is_staff=False)
    orders = Order.objects.filter(user=customer).prefetch_related("items")
    spent = orders.exclude(status=Order.CANCELLED).aggregate(s=Sum("total"))["s"] or Decimal("0")
    profile = getattr(customer, "profile", None)
    return render(request, "dashboard/customer_detail.html", {"customer": customer, "orders": orders, "spent": spent, "profile": profile})


@owner_required
@require_POST
def customer_toggle(request, pk):
    customer = get_object_or_404(User, pk=pk, is_staff=False)
    customer.is_active = not customer.is_active
    customer.save(update_fields=["is_active"])
    messages.success(request, f"Account {'re-enabled' if customer.is_active else 'disabled'}.")
    return redirect("dashboard:customer_detail", pk=pk)


# ------------------------------------------------------------------ enquiries
@owner_required
def enquiry_list(request):
    qs = ContactEnquiry.objects.all()
    state = request.GET.get("state", "")
    if state == "open":
        qs = qs.filter(is_resolved=False)
    elif state == "resolved":
        qs = qs.filter(is_resolved=True)
    page = _page(request, qs)
    return render(request, "dashboard/enquiry_list.html", {"page_obj": page, "enquiries": page.object_list, "state": state, "qs": _qs_without_page(request)})


@owner_required
def enquiry_detail(request, pk):
    enquiry = get_object_or_404(ContactEnquiry, pk=pk)
    if request.method == "POST":
        if request.POST.get("action") == "delete":
            enquiry.delete()
            messages.success(request, "Enquiry deleted.")
            return redirect("dashboard:enquiry_list")
        enquiry.is_resolved = not enquiry.is_resolved
        enquiry.save(update_fields=["is_resolved"])
        messages.success(request, "Marked as resolved." if enquiry.is_resolved else "Re-opened.")
        return redirect("dashboard:enquiry_detail", pk=pk)
    return render(request, "dashboard/enquiry_detail.html", {"enquiry": enquiry})


# ------------------------------------------------------------------ store settings
@owner_required
def store_settings(request):
    site = SiteSetting.load()
    form = SiteSettingForm(request.POST or None, instance=site)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Store settings saved.")
        return redirect("dashboard:settings")
    return render(request, "dashboard/settings.html", {"form": form})


# ------------------------------------------------------------------ generic CRUD (categories, coupons, banners, FAQs)
CRUD = {
    "categories": {
        "model": Category, "form": CategoryForm, "title": "Categories", "singular": "category",
        "queryset": lambda: Category.objects.annotate(product_count=Count("products")),
        "columns": [("Name", "name"), ("Products", "product_count"), ("Order", "sort_order"), ("Visible", "is_active")],
        "hint": "Categories group your products in the shop menu. A category can only be deleted once it has no products.",
    },
    "coupons": {
        "model": Coupon, "form": CouponForm, "title": "Discounts & coupons", "singular": "coupon",
        "queryset": lambda: Coupon.objects.all(),
        "columns": [("Code", "code"), ("Offer", "label"), ("Min order", "min_order_amount"), ("Used", "used_count"), ("Active", "is_active")],
        "hint": "Customers enter a code in their cart. Set a minimum order, an expiry, or a usage limit if you like.",
    },
    "banners": {
        "model": Banner, "form": BannerForm, "title": "Home page banners", "singular": "banner",
        "queryset": lambda: Banner.objects.all(),
        "columns": [("Title", "title"), ("Link", "link"), ("Order", "sort_order"), ("Showing", "is_active")],
        "hint": "Banners appear at the top of the home page. Use a landscape or portrait photo of about 1200 x 1400 px.",
    },
    "faqs": {
        "model": FAQ, "form": FAQForm, "title": "FAQs", "singular": "question",
        "queryset": lambda: FAQ.objects.all(),
        "columns": [("Question", "question"), ("Order", "sort_order"), ("Showing", "is_active")],
        "hint": "These appear on the FAQ page and also power the shop assistant's answers.",
    },
}


CRUD["reviews"] = {
    "model": Review, "form": ReviewAdminForm, "title": "Customer reviews", "singular": "review", "no_create": True,
    "queryset": lambda: Review.objects.select_related("product"),
    "columns": [("Product", "product"), ("Rating", "rating"), ("By", "name"), ("Verified", "verified"), ("Showing", "is_approved")],
    "hint": "Hide a review by switching 'Showing' off. Hidden reviews don't count toward the rating.",
}
CRUD["subscribers"] = {
    "model": Subscriber, "form": SubscriberForm, "title": "Newsletter subscribers", "singular": "subscriber",
    "queryset": lambda: Subscriber.objects.all(), "export": True,
    "columns": [("Email", "email"), ("Joined", "created_at")],
    "hint": "People who signed up from the footer. Download the list to use in your email tool.",
}


@owner_required
def subscriber_export(request):
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="subscribers.csv"'
    writer = csv.writer(response)
    writer.writerow(["email", "joined"])
    for sub in Subscriber.objects.all():
        writer.writerow([sub.email, sub.created_at.strftime("%Y-%m-%d")])
    return response


def _cfg(key):
    cfg = CRUD.get(key)
    if cfg is None:
        raise Http404
    return cfg


@owner_required
def crud_list(request, key):
    cfg = _cfg(key)
    page = _page(request, cfg["queryset"]())
    return render(request, "dashboard/crud_list.html", {"cfg": cfg, "key": key, "page_obj": page, "objects": page.object_list, "qs": _qs_without_page(request)})


@owner_required
def crud_edit(request, key, pk=None):
    cfg = _cfg(key)
    obj = get_object_or_404(cfg["model"], pk=pk) if pk else None
    form = cfg["form"](request.POST or None, request.FILES or None, instance=obj)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        messages.success(request, f"Saved {cfg['singular']} “{saved}”.")
        return redirect("dashboard:crud_list", key=key)
    return render(request, "dashboard/crud_form.html", {"cfg": cfg, "key": key, "form": form, "obj": obj})


@owner_required
@require_POST
def crud_delete(request, key, pk):
    cfg = _cfg(key)
    obj = get_object_or_404(cfg["model"], pk=pk)
    try:
        obj.delete()
        messages.success(request, f"Deleted {cfg['singular']}.")
    except ProtectedError:
        messages.error(request, f"This {cfg['singular']} is still in use (it has products). Move or delete those first.")
    return redirect("dashboard:crud_list", key=key)
