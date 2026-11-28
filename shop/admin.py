from django.contrib import admin

from .models import (
    Banner, Category, ContactEnquiry, Coupon, FAQ, Order, OrderEvent, OrderItem, Product, ProductImage,
    Review, SiteSetting, Subscriber, UserProfile, Wishlist,
)


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "sku", "category", "price", "discount_price", "stock", "is_active")
    list_filter = ("category", "is_active", "is_new_arrival", "is_best_seller")
    search_fields = ("name", "sku")
    inlines = [ProductImageInline]


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("order_number", "full_name", "status", "total", "created_at")
    list_filter = ("status", "payment_method")
    search_fields = ("order_number", "full_name", "email")
    inlines = [OrderItemInline]


for model in (Category, Coupon, Banner, FAQ, ContactEnquiry, Review, SiteSetting, Subscriber, UserProfile, Wishlist, OrderEvent):
    admin.site.register(model)
