from django.contrib.auth import views as auth_views
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="dashboard")),
    path(
        "accounts/login/",
        auth_views.LoginView.as_view(redirect_authenticated_user=True),
        name="login",
    ),
    # Django only accepts POST for logout, so a link or image tag can't log someone out.
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("", include("visits.urls")),
]
