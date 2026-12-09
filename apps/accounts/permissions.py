"""Utilitas kontrol hak akses (authorization) bersama untuk seluruh modul B-Doc.

Contoh penggunaan:

    from apps.accounts.permissions import admin_required, AdminRequiredMixin, can_manage_object

    @admin_required
    def admin_only_view(request): ...

    class AdminOnlyListView(AdminRequiredMixin, ListView): ...

    if not can_manage_object(request.user, record.uploaded_by):
        raise PermissionDenied
"""

from functools import wraps

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.db.models import QuerySet


def is_administrator(user) -> bool:
    """Memeriksa apakah pengguna terautentikasi dan memiliki hak Administrator."""
    return bool(user and user.is_authenticated and getattr(user, "is_administrator", False))


def admin_required(view_func):
    """Decorator view yang mewajibkan autentikasi dan peran Administrator (HTTP 403 bila ditolak)."""

    @login_required
    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not is_administrator(request.user):
            raise PermissionDenied("Halaman ini hanya dapat diakses oleh Administrator.")
        return view_func(request, *args, **kwargs)

    return _wrapped


class AdminRequiredMixin(LoginRequiredMixin):
    """Mixin class-based view yang mewajibkan autentikasi dan peran Administrator."""

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and not is_administrator(request.user):
            raise PermissionDenied("Halaman ini hanya dapat diakses oleh Administrator.")
        return super().dispatch(request, *args, **kwargs)


def can_manage_object(user, owner) -> bool:
    """Memeriksa izin pengelolaan objek: Administrator memiliki akses penuh, pengguna lain hanya miliknya."""
    if not (user and user.is_authenticated):
        return False
    return is_administrator(user) or (owner is not None and owner.pk == user.pk)


def filter_owned(queryset: QuerySet, user, owner_field: str = "user") -> QuerySet:
    """Menyaring queryset sesuai hak akses: Administrator melihat seluruh data, pengguna lain hanya miliknya."""
    if is_administrator(user):
        return queryset
    return queryset.filter(**{owner_field: user})
