from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path("django-admin/", admin.site.urls),  # raw Django admin (developer use)
    path("owner/", include("dashboard.urls")),  # the boutique owner's dashboard
    path("", include("shop.urls")),
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
]

handler404 = "shop.views.page_not_found"
handler403 = "shop.views.permission_denied"
