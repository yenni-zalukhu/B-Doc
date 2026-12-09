from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import LoginView, LogoutView
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.activity_logs.constants import Action, Module
from apps.activity_logs.services import record_activity

from .forms import (
    AdminSetPasswordForm,
    BDocAuthenticationForm,
    BDocPasswordChangeForm,
    ProfileForm,
    UserCreateForm,
    UserFilterForm,
    UserUpdateForm,
    admin_remains_after_change,
)
from .permissions import admin_required

User = get_user_model()


class BDocLoginView(LoginView):
    """Halaman login internal untuk pegawai B-Doc (username atau email)."""

    template_name = "accounts/login.html"
    authentication_form = BDocAuthenticationForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        response = super().form_valid(form)
        if form.cleaned_data.get("remember_me"):
            # Pertahankan sesi selama SESSION_COOKIE_AGE meskipun browser ditutup.
            self.request.session.set_expiry(settings.SESSION_COOKIE_AGE)
        else:
            # Akhiri sesi secara otomatis ketika browser ditutup.
            self.request.session.set_expiry(0)
        return response


class BDocLogoutView(LogoutView):
    """Menangani proses logout pengguna melalui HTTP POST (aman dari CSRF)."""

    next_page = "accounts:login"

    def post(self, request, *args, **kwargs):
        was_authenticated = request.user.is_authenticated
        response = super().post(request, *args, **kwargs)
        if was_authenticated:
            messages.info(request, "Anda telah keluar dari sistem.")
        return response


@login_required
def profile_view(request: HttpRequest) -> HttpResponse:
    """Menampilkan dan memperbarui profil pengguna serta mengubah kata sandi."""
    profile_form = ProfileForm(instance=request.user)
    password_form = BDocPasswordChangeForm(user=request.user)

    if request.method == "POST":
        action_type = request.POST.get("form_action")
        if action_type == "update_profile":
            profile_form = ProfileForm(request.POST, instance=request.user)
            if profile_form.is_valid():
                profile_form.save()
                record_activity(
                    user=request.user,
                    action=Action.PROFILE_UPDATE,
                    module=Module.ACCOUNTS,
                    description=f"Pengguna {request.user.username} memperbarui informasi profil.",
                    request=request,
                )
                messages.success(request, "Informasi profil berhasil diperbarui.")
                return redirect("accounts:profile")
        elif action_type == "change_password":
            password_form = BDocPasswordChangeForm(user=request.user, data=request.POST)
            if password_form.is_valid():
                updated_user = password_form.save()
                # Perbarui hash autentikasi agar sesi pengguna tetap aktif setelah kata sandi berubah.
                update_session_auth_hash(request, updated_user)
                record_activity(
                    user=request.user,
                    action=Action.PASSWORD_CHANGE,
                    module=Module.ACCOUNTS,
                    description=f"Pengguna {request.user.username} mengubah kata sandi.",
                    request=request,
                )
                messages.success(request, "Kata sandi berhasil diperbarui.")
                return redirect("accounts:profile")

    return render(
        request,
        "accounts/profile.html",
        {
            "page_title": "Profil Pengguna",
            "profile_form": profile_form,
            "password_form": password_form,
        },
    )


@admin_required
def user_list(request: HttpRequest) -> HttpResponse:
    """Daftar pengguna dengan pencarian, filter peran/status, dan pagination."""
    filter_form = UserFilterForm(request.GET or None)
    users_qs = User.objects.all().order_by("username")

    if filter_form.is_valid():
        q = (filter_form.cleaned_data.get("q") or "").strip()
        role = filter_form.cleaned_data.get("role")
        status = filter_form.cleaned_data.get("status")
        if q:
            users_qs = users_qs.filter(
                Q(username__icontains=q)
                | Q(first_name__icontains=q)
                | Q(last_name__icontains=q)
                | Q(email__icontains=q)
                | Q(employee_id__icontains=q)
                | Q(department__icontains=q)
            )
        if role:
            users_qs = users_qs.filter(role=role)
        if status == "active":
            users_qs = users_qs.filter(is_active=True)
        elif status == "inactive":
            users_qs = users_qs.filter(is_active=False)

    paginator = Paginator(users_qs, 15)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "accounts/user_list.html",
        {
            "page_title": "Manajemen Pengguna",
            "filter_form": filter_form,
            "page_obj": page_obj,
            "total_users": User.objects.count(),
            "active_users": User.objects.filter(is_active=True).count(),
        },
    )


@admin_required
def user_create(request: HttpRequest) -> HttpResponse:
    """Menambahkan akun pengguna baru oleh Administrator."""
    if request.method == "POST":
        form = UserCreateForm(request.POST)
        if form.is_valid():
            new_user = form.save()
            record_activity(
                user=request.user,
                action=Action.USER_CREATE,
                module=Module.ACCOUNTS,
                description=(
                    f"Menambahkan pengguna '{new_user.username}' "
                    f"(peran: {new_user.get_role_display()})."
                ),
                request=request,
            )
            messages.success(request, f"Pengguna '{new_user.username}' berhasil ditambahkan.")
            return redirect("accounts:user_list")
    else:
        form = UserCreateForm()

    return render(
        request,
        "accounts/user_form.html",
        {
            "page_title": "Tambah Pengguna",
            "form": form,
            "is_create": True,
        },
    )


@admin_required
def user_edit(request: HttpRequest, pk: int) -> HttpResponse:
    """Mengubah informasi dan hak akses pengguna oleh Administrator."""
    target_user = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        form = UserUpdateForm(request.POST, instance=target_user, acting_user=request.user)
        if form.is_valid():
            updated = form.save()
            record_activity(
                user=request.user,
                action=Action.USER_UPDATE,
                module=Module.ACCOUNTS,
                description=(
                    f"Memperbarui akun '{updated.username}' "
                    f"(peran: {updated.get_role_display()}, aktif: {updated.is_active})."
                ),
                request=request,
            )
            messages.success(request, f"Data pengguna '{updated.username}' berhasil diperbarui.")
            return redirect("accounts:user_list")
    else:
        form = UserUpdateForm(instance=target_user, acting_user=request.user)

    return render(
        request,
        "accounts/user_form.html",
        {
            "page_title": f"Edit Pengguna: {target_user.username}",
            "form": form,
            "target_user": target_user,
            "is_create": False,
        },
    )


@admin_required
@require_POST
def user_toggle_active(request: HttpRequest, pk: int) -> HttpResponse:
    """Mengaktifkan atau menonaktifkan akun pengguna."""
    target_user = get_object_or_404(User, pk=pk)

    if target_user.pk == request.user.pk:
        messages.error(request, "Anda tidak dapat menonaktifkan akun Anda sendiri.")
        return redirect("accounts:user_list")

    if target_user.is_active and target_user.is_administrator and not admin_remains_after_change(target_user):
        messages.error(request, "Harus tersisa minimal satu Administrator aktif.")
        return redirect("accounts:user_list")

    target_user.is_active = not target_user.is_active
    target_user.save(update_fields=["is_active"])

    action = Action.USER_ACTIVATE if target_user.is_active else Action.USER_DEACTIVATE
    status_text = "diaktifkan" if target_user.is_active else "dinonaktifkan"
    record_activity(
        user=request.user,
        action=action,
        module=Module.ACCOUNTS,
        description=f"Akun '{target_user.username}' {status_text} oleh {request.user.username}.",
        request=request,
    )
    messages.success(request, f"Akun '{target_user.username}' berhasil {status_text}.")
    return redirect("accounts:user_list")


@admin_required
def user_reset_password(request: HttpRequest, pk: int) -> HttpResponse:
    """Mengatur ulang kata sandi pengguna oleh Administrator."""
    target_user = get_object_or_404(User, pk=pk)
    if request.method == "POST":
        form = AdminSetPasswordForm(user=target_user, data=request.POST)
        if form.is_valid():
            form.save()
            if target_user.pk == request.user.pk:
                update_session_auth_hash(request, target_user)
            record_activity(
                user=request.user,
                action=Action.USER_RESET_PASSWORD,
                module=Module.ACCOUNTS,
                description=f"Kata sandi akun '{target_user.username}' direset oleh {request.user.username}.",
                request=request,
            )
            messages.success(request, f"Kata sandi untuk '{target_user.username}' berhasil diperbarui.")
            return redirect("accounts:user_list")
    else:
        form = AdminSetPasswordForm(user=target_user)

    return render(
        request,
        "accounts/user_reset_password.html",
        {
            "page_title": f"Reset Kata Sandi: {target_user.username}",
            "form": form,
            "target_user": target_user,
        },
    )
