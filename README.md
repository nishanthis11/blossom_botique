# Blossom Boutique

Django e-commerce site for a women's fashion boutique: storefront, owner dashboard, shop assistant chatbot.

## Quick start
```
./setup.sh                      # venv, install, makemigrations, migrate, demo data
. .venv/bin/activate && python manage.py runserver
```
Shop: http://127.0.0.1:8000/  ·  Owner panel: http://127.0.0.1:8000/owner/
The owner password is printed once by `seed_demo` (or pass `--owner-password`). Demo customer: `demo@example.com` / `demo-customer-123`.
For a real shop skip `--demo-orders`, run `python manage.py createsuperuser` and add your own products.

## Storefront extras
Product reviews and ratings (verified-buyer badge), recently viewed, size guide, newsletter signup, home-page testimonials, printable invoices, wishlist, coupons, order tracking, shop assistant chatbot.

## Owner dashboard (/owner/)
Overview KPIs, 14-day sales bars, recent orders, low-stock alerts · Products (multi-photo upload, sale price, sizes, colours, stock, SKU, New/Best-seller flags, show/hide) · Orders (status, courier number, paid flag, cancel with automatic restock) · Customers · Categories · Coupons · Home banners · FAQs · Enquiries · Reviews (hide/show) · Newsletter subscribers (CSV export) · Store settings (name, contact, shipping fee, free-shipping threshold, UPI ID, About text).

## Configuration (environment variables)
| Variable | Purpose |
|---|---|
| `DJANGO_DEBUG` | `1` dev (default), `0` production |
| `DJANGO_SECRET_KEY` | required when DEBUG=0 |
| `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS` | comma separated |
| `DB_ENGINE=mysql`, `DB_NAME/USER/PASSWORD/HOST/PORT` | switch to MySQL (`pip install mysqlclient`) |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | optional; chatbot works without them using FAQs + catalogue |
| `EMAIL_*`, `DEFAULT_FROM_EMAIL` | SMTP for order emails (console backend by default) |

## Production notes
`DJANGO_DEBUG=0`, then `python manage.py collectstatic`. Static files are served by WhiteNoise; serve `/media/` (uploaded photos) from your web server. Payments are Cash on delivery and UPI/bank transfer (manual confirmation by the owner); no payment gateway is integrated.

## Known simplifications
Stock is tracked per product, not per size/colour. Product images from `seed_demo` are flat illustrations, not photos; replace them in Dashboard > Products. Fonts, Bootstrap and icons load from CDNs.
