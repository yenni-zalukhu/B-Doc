from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.BDocLoginView.as_view(), name="login"),
    path("logout/", views.BDocLogoutView.as_view(), name="logout"),
    path("profile/", views.profile_view, name="profile"),
]
