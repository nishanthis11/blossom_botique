from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("", views.index, name="index"),
    path("login/", views.owner_login, name="login"),
    path("logout/", views.owner_logout, name="logout"),

    path("products/", views.product_list, name="product_list"),
    path("products/new/", views.product_edit, name="product_create"),
    path("products/<int:pk>/", views.product_edit, name="product_edit"),
    path("products/<int:pk>/toggle/", views.product_toggle, name="product_toggle"),
    path("products/<int:pk>/delete/", views.product_delete, name="product_delete"),

    path("orders/", views.order_list, name="order_list"),
    path("orders/<int:pk>/", views.order_detail, name="order_detail"),

    path("customers/", views.customer_list, name="customer_list"),
    path("customers/<int:pk>/", views.customer_detail, name="customer_detail"),
    path("customers/<int:pk>/toggle/", views.customer_toggle, name="customer_toggle"),

    path("enquiries/", views.enquiry_list, name="enquiry_list"),
    path("enquiries/<int:pk>/", views.enquiry_detail, name="enquiry_detail"),

    path("subscribers/export/", views.subscriber_export, name="subscriber_export"),
    path("settings/", views.store_settings, name="settings"),

    # Categories, coupons, banners and FAQs share one set of generic screens.
    path("manage/<slug:key>/", views.crud_list, name="crud_list"),
    path("manage/<slug:key>/new/", views.crud_edit, name="crud_create"),
    path("manage/<slug:key>/<int:pk>/", views.crud_edit, name="crud_edit"),
    path("manage/<slug:key>/<int:pk>/delete/", views.crud_delete, name="crud_delete"),
]
