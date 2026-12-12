from django.urls import path
from django.contrib import admin
from django.contrib.auth import views as auth
from shop import views as v, security, live, push_views

urlpatterns = [
    path("", v.home),
    path("shop/<str:code>/", v.home),
    path("product/<int:pk>/", v.product),
    path("photo/<int:pk>/", v.photo),
    path("list/<str:code>/", v.cart),
    path("brief/<str:code>/", v.project_brief),
    path("shortlist/<str:code>/", v.shortlist),
    path("checkout/<str:code>/", v.submit),
    path("reorder/<uuid:pk>/", v.reorder),
    path(
        "login/",
        auth.LoginView.as_view(
            template_name="account.html", extra_context={"title": "Sign in"}
        ),
        name="login",
    ),
    path("logout/", auth.LogoutView.as_view()),
    path("register/", v.register),
    path("activate/<str:token>/", v.activate),
    path(
        "reset/",
        v.SitePasswordResetView.as_view(
            template_name="account.html",
            extra_context={"title": "Reset password"},
            success_url="/reset/sent/",
        ),
    ),
    path("reset/sent/", v.sent),
    path(
        "reset/<uidb64>/<token>/",
        auth.PasswordResetConfirmView.as_view(
            template_name="account.html",
            extra_context={"title": "Choose a password"},
            success_url="/login/",
        ),
        name="password_reset_confirm",
    ),
    path("mfa/", security.mfa),
    path("admin/", admin.site.urls),
    path("projects/", v.projects),
    path("order/<uuid:pk>/", v.order),
    path("order/<uuid:pk>/update/", v.update),
    path("file/<uuid:pk>/<str:kind>/<int:item>/", v.asset),
    path("document/<uuid:pk>/<str:kind>/<int:item>/", v.document),
    path("staff/", v.desk),
    path("staff-push.js", push_views.worker),
    path("staff/alert/<int:pk>/", push_views.incoming),
    path("staff/<str:code>/notifications/", push_views.preferences),
    path("staff/<str:code>/notifications/device/", push_views.device),
    path("staff/<str:code>/<str:role>/stream/", live.stream),
    path("staff/<str:code>/inbox/read/", live.mark_read),
    path("staff/<str:code>/<str:role>/", v.desk),
    path("catalog/<str:code>/<int:pk>/", v.catalog),
    path("inventory/<str:code>/", v.inventory),
    path("export/<str:code>/", v.export),
]
