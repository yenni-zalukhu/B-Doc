from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from .forms import BDocAuthenticationForm


class BDocLoginView(LoginView):
    """Halaman login internal untuk pegawai B-Doc."""

    template_name = "accounts/login.html"
    authentication_form = BDocAuthenticationForm
    redirect_authenticated_user = True


class BDocLogoutView(LogoutView):
    """Menangani proses logout pengguna melalui HTTP POST."""

    next_page = "accounts:login"


@login_required
def profile_view(request: HttpRequest) -> HttpResponse:
    """Menampilkan informasi akun pengguna yang sedang login."""
    return render(
        request,
        "accounts/profile.html",
        {
            "page_title": "Profil Pengguna",
        },
    )
