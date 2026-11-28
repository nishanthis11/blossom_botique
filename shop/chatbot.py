"""Blossom's shop assistant.

Works with no API key: it answers from the owner's FAQ entries, store settings and
live catalogue. If GEMINI_API_KEY is set, Gemini writes the reply, but only from
that same store information, and any failure silently falls back to the rules.
"""
import json
import logging
import re
import urllib.error
import urllib.request

from django.conf import settings
from django.db.models import Q
from django.urls import reverse

from .models import FAQ, Product, SiteSetting, money_text

logger = logging.getLogger(__name__)

STOP = {
    "the", "and", "for", "you", "are", "can", "what", "how", "do", "does", "have", "with", "your", "any", "this",
    "that", "from", "about", "where", "when", "which", "please", "would", "could", "need", "want", "show", "get",
    "looking", "something", "some", "there", "has", "its", "our", "his", "her", "not", "but", "was", "will",
}

PRODUCT_HINTS = re.compile(r"\b(show|looking|recommend|suggest|have|buy|find|want|need|wear|gift|under|below)\b", re.I)


def _words(text):
    return [w for w in re.findall(r"[a-z]{3,}", text.lower()) if w not in STOP]


def _find_products(message, limit=3):
    words = _words(message)
    if not words:
        return []
    q = Q()
    for w in words:
        stem = w[:-1] if w.endswith("s") and len(w) > 4 else w
        q |= Q(name__icontains=stem) | Q(category__name__icontains=stem) | Q(colors__icontains=stem)
    products = list(
        Product.objects.active().filter(q).filter(stock__gt=0).prefetch_related("images").distinct()[:limit]
    )
    return products


def _cards(products):
    out = []
    for p in products:
        img = p.primary_image
        out.append(
            {
                "name": p.name,
                "price": money_text(p.current_price),
                "url": p.get_absolute_url(),
                "image": img.image.url if img else "",
            }
        )
    return out


def _best_faq(message):
    words = set(_words(message))
    if not words:
        return None
    best, best_score = None, 0
    for faq in FAQ.objects.filter(is_active=True):
        score = 2 * len(words & set(_words(faq.question))) + len(words & set(_words(faq.answer)))
        if score > best_score:
            best, best_score = faq, score
    return best if best_score >= 2 else None


def _contact_line(site):
    bits = []
    if site.phone:
        bits.append(f"call {site.phone}")
    if site.email:
        bits.append(f"email {site.email}")
    return (" or ".join(bits)) if bits else "use the Contact page"


# ------------------------------------------------------------------ rules
def _rules(message, site):
    m = message.lower()

    if re.search(r"\b(hi|hello|hey|namaste|good (morning|evening|afternoon))\b", m) and len(m) < 40:
        return {"reply": f"Hello, and welcome to {site.store_name}. Ask me about sizes, delivery, payments, your order, or tell me what you're looking for.", "products": []}

    if re.search(r"track|where is my|order status|my order", m):
        return {
            "reply": f"You can follow an order any time on the Track Order page ({reverse('track_order')}), using your order number and email. If you have an account, Order History shows the same timeline.",
            "products": [],
        }

    if re.search(r"shipping (fee|cost|charge)|delivery (fee|cost|charge)|free (shipping|delivery)", m):
        free = (
            f" Shipping is free on orders above {money_text(site.free_shipping_above)}."
            if site.free_shipping_above and site.free_shipping_above > 0
            else ""
        )
        return {"reply": f"Shipping is {money_text(site.shipping_fee)} per order.{free}", "products": []}

    if re.search(r"\b(pay|payment|cod|cash on delivery|upi|card)\b", m):
        upi = f" For UPI, our ID is {site.upi_id}." if site.upi_id else ""
        return {"reply": f"You can choose cash on delivery or UPI / bank transfer at checkout.{upi}", "products": []}

    if re.search(r"coupon|promo|discount code|voucher", m):
        return {"reply": "Enter your coupon code in the cart before checkout. If it doesn't apply, the cart will tell you why (minimum order, expiry, and so on).", "products": []}

    faq = _best_faq(message)
    if faq:
        return {"reply": faq.answer, "products": []}

    if re.search(r"contact|phone|call|email|address|located|visit|store hours|opening", m):
        parts = [f"You can {_contact_line(site)}."]
        if site.address:
            parts.append(f"We're at {site.address.replace(chr(10), ', ')}.")
        if site.opening_hours:
            parts.append(f"Hours: {site.opening_hours}.")
        return {"reply": " ".join(parts), "products": []}

    products = _find_products(message)
    if products:
        return {"reply": "Here are a few pieces that match:", "products": _cards(products)}

    return {
        "reply": f"I'm not sure about that one. You could {_contact_line(site)}, and we'll help personally. Or ask me about delivery, payments, sizes, or what's new.",
        "products": [],
    }


# ------------------------------------------------------------------ gemini
def _system_prompt(site):
    faqs = "\n".join(f"Q: {f.question}\nA: {f.answer}" for f in FAQ.objects.filter(is_active=True)[:25])
    catalogue = "\n".join(
        f"- {p.name} ({p.category.name}) {money_text(p.current_price)}"
        f"{' on sale' if p.on_sale else ''}; sizes: {p.sizes or 'n/a'}; colours: {p.colors or 'n/a'}; "
        f"{'in stock' if p.in_stock else 'sold out'}"
        for p in Product.objects.active().select_related("category")[:60]
    )
    return (
        f"You are the friendly shop assistant for {site.store_name}, a women's fashion boutique. "
        "Answer briefly (under 70 words), warmly and plainly. Use ONLY the store information below. "
        "If the answer is not there, say you're not sure and suggest contacting the store; never invent policies, "
        "prices or stock.\n\n"
        f"Shipping fee: {money_text(site.shipping_fee)}; free above: {money_text(site.free_shipping_above)}.\n"
        f"Payments: cash on delivery, UPI/bank transfer. Contact: {_contact_line(site)}. "
        f"Hours: {site.opening_hours or 'not listed'}.\n\nFAQ:\n{faqs}\n\nCatalogue:\n{catalogue}"
    )


def _gemini(message, history, site):
    contents = []
    for turn in history[-6:]:
        role = "user" if turn.get("role") == "user" else "model"
        text = str(turn.get("text", ""))[:500]
        if text:
            contents.append({"role": role, "parts": [{"text": text}]})
    contents.append({"role": "user", "parts": [{"text": message}]})
    body = json.dumps(
        {
            "system_instruction": {"parts": [{"text": _system_prompt(site)}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.4, "maxOutputTokens": 300},
        }
    ).encode()
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent"
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json", "x-goog-api-key": settings.GEMINI_API_KEY}
    )
    with urllib.request.urlopen(req, timeout=12) as resp:
        data = json.loads(resp.read().decode())
    parts = data["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts).strip()


def reply(message, history=None):
    site = SiteSetting.load()
    history = history if isinstance(history, list) else []
    if settings.GEMINI_API_KEY:
        try:
            text = _gemini(message, history, site)
            if text:
                products = _find_products(message) if PRODUCT_HINTS.search(message) else []
                return {"reply": text, "products": _cards(products)}
        except (urllib.error.URLError, KeyError, IndexError, ValueError, TimeoutError):
            logger.warning("Gemini call failed; using rule-based reply", exc_info=True)
    return _rules(message, site)
