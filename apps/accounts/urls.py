from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.BDocLoginView.as_view(), name="login"),
    path("logout/", views.BDocLogoutView.as_view(), name="logout"),
    path("profile/", views.profile_view, name="profile"),
    path("users/", views.user_list, name="user_list"),
    path("users/create/", views.user_create, name="user_create"),
    path("users/<int:pk>/edit/", views.user_edit, name="user_edit"),
    path("users/<int:pk>/toggle-active/", views.user_toggle_active, name="user_toggle_active"),
    path("users/<int:pk>/reset-password/", views.user_reset_password, name="user_reset_password"),
]
