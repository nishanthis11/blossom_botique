from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views
from .forms import EmailAuthForm

urlpatterns = [
    path("", views.home, name="home"),
    path("shop/", views.shop_all, name="shop_all"),
    path("new-arrivals/", views.new_arrivals, name="new_arrivals"),
    path("best-sellers/", views.best_sellers, name="best_sellers"),
    path("category/<slug:slug>/", views.category_detail, name="category"),
    path("product/<slug:slug>/", views.product_detail, name="product_detail"),
    path("product/<slug:slug>/review/", views.review_add, name="review_add"),
    path("newsletter/", views.newsletter, name="newsletter"),
    path("about/", views.about, name="about"),
    path("contact/", views.contact, name="contact"),
    path("faq/", views.faq, name="faq"),

    path("wishlist/", views.wishlist, name="wishlist"),
    path("wishlist/toggle/<int:pk>/", views.wishlist_toggle, name="wishlist_toggle"),

    path("cart/", views.cart_view, name="cart"),
    path("cart/add/", views.cart_add, name="cart_add"),
    path("cart/update/", views.cart_update, name="cart_update"),
    path("cart/remove/", views.cart_remove, name="cart_remove"),
    path("cart/coupon/", views.cart_coupon, name="cart_coupon"),
    path("checkout/", views.checkout, name="checkout"),
    path("order/confirmed/<str:number>/", views.order_confirmation, name="order_confirmation"),

    path("account/login/", auth_views.LoginView.as_view(
        template_name="shop/login.html", authentication_form=EmailAuthForm, redirect_authenticated_user=True), name="login"),
    path("account/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("account/register/", views.register, name="register"),
    path("account/password/", auth_views.PasswordChangeView.as_view(
        template_name="shop/password_change.html", success_url=reverse_lazy("profile")), name="password_change"),
    path("account/", views.profile, name="profile"),
    path("account/orders/", views.order_history, name="order_history"),
    path("account/orders/<str:number>/", views.order_detail, name="order_detail"),
    path("account/orders/<str:number>/invoice/", views.order_invoice, name="order_invoice"),
    path("account/orders/<str:number>/cancel/", views.order_cancel, name="order_cancel"),
    path("track/", views.track_order, name="track_order"),

    path("chatbot/", views.chatbot, name="chatbot"),
]
