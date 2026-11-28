from django.conf import settings

from .models import Category, ContactEnquiry, SiteSetting, Wishlist


def get_site(request):
    """One SiteSetting query per request, shared by views and templates."""
    if not hasattr(request, "_site_setting"):
        request._site_setting = SiteSetting.load()
    return request._site_setting


def storefront(request):
    # The owner dashboard and Django admin have their own chrome.
    if request.path.startswith(("/owner/", "/django-admin/")):
        ctx = {"site": get_site(request), "currency": settings.CURRENCY_SYMBOL}
        if request.path.startswith("/owner/") and request.user.is_authenticated and request.user.is_staff:
            ctx["open_enquiries_nav"] = ContactEnquiry.objects.filter(is_resolved=False).count()
        return ctx

    cart = request.session.get("cart", {})
    cart_count = sum(v.get("qty", 0) for v in cart.values())
    wished_ids = set()
    if request.user.is_authenticated:
        wished_ids = set(Wishlist.objects.filter(user=request.user).values_list("product_id", flat=True))
    return {
        "site": get_site(request),
        "currency": settings.CURRENCY_SYMBOL,
        "nav_categories": Category.objects.filter(is_active=True),
        "cart_count": cart_count,
        "wished_ids": wished_ids,
        "wishlist_count": len(wished_ids),
    }
