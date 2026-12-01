from django.conf import settings
from django.urls import path, include
from core.auth import LimitedLoginView
urlpatterns = [path("accounts/login/", LimitedLoginView.as_view(), name="login"), path("accounts/", include("django.contrib.auth.urls")), path("", include("core.urls"))]
if settings.DEBUG:
    from django.contrib import admin
    urlpatterns.insert(0, path("admin/", admin.site.urls))
