from decimal import Decimal, InvalidOperation

from django import template
from django.conf import settings

register = template.Library()


@register.filter
def money(value):
    """12999 -> ₹12,999 ; 499.5 -> ₹499.50"""
    try:
        v = Decimal(value)
    except (InvalidOperation, TypeError, ValueError):
        return value
    s = f"{v:,.2f}"
    if s.endswith(".00"):
        s = s[:-3]
    return f"{settings.CURRENCY_SYMBOL}{s}"


@register.filter
def attr(obj, name):
    """Look up an attribute (calling it if callable) - used by generic dashboard tables."""
    value = getattr(obj, name, "")
    return value() if callable(value) else value


@register.filter
def status_class(status):
    return {
        "pending": "st-pending",
        "confirmed": "st-confirmed",
        "shipped": "st-shipped",
        "out_for_delivery": "st-shipped",
        "delivered": "st-delivered",
        "cancelled": "st-cancelled",
    }.get(status, "st-pending")


@register.filter
def split(value, sep=","):
    return [p.strip() for p in str(value).split(sep) if p.strip()]


@register.simple_tag
def wished(product, wished_ids):
    return product.pk in wished_ids


@register.filter
def stars(value):
    """4.3 -> ['solid','solid','solid','solid','regular'] for Font Awesome star icons."""
    try:
        n = int(round(float(value)))
    except (TypeError, ValueError):
        n = 0
    return ["solid" if i < n else "regular" for i in range(5)]
