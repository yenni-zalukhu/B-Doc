"""Aturan hak akses untuk melihat dan menghapus riwayat upload Excel."""

from __future__ import annotations

from django.db.models import QuerySet

from apps.accounts.models import User
from apps.excel_processing.models import ExcelUpload


def is_admin_user(user) -> bool:
    """Memeriksa apakah pengguna memiliki hak akses Administrator."""
    if not user or not user.is_authenticated:
        return False
    return bool(user.is_superuser or getattr(user, "role", None) == User.Role.ADMIN)


def can_view_upload(user, upload: ExcelUpload) -> bool:
    """Menentukan apakah pengguna boleh melihat detail dan preview file Excel.

    - Administrator dan Operator Dokumen dapat melihat seluruh file upload.
    - Pegawai (Staff) hanya dapat melihat file yang diunggahnya sendiri.
    """
    if not user or not user.is_authenticated:
        return False
    if is_admin_user(user) or getattr(user, "role", None) == User.Role.OPERATOR:
        return True
    return upload.uploaded_by_id == user.id


def can_delete_upload(user, upload: ExcelUpload) -> bool:
    """Menentukan apakah pengguna boleh menghapus file Excel dari riwayat.

    - Administrator dapat menghapus seluruh file upload.
    - Pengguna non-admin hanya dapat menghapus file miliknya sendiri.
    """
    if not user or not user.is_authenticated:
        return False
    if is_admin_user(user):
        return True
    return upload.uploaded_by_id == user.id


def get_accessible_uploads_queryset(user) -> QuerySet[ExcelUpload]:
    """Mengembalikan queryset ExcelUpload sesuai hak akses pengguna."""
    base_qs = ExcelUpload.objects.select_related("uploaded_by", "selected_sheet")
    if not user or not user.is_authenticated:
        return base_qs.none()
    if is_admin_user(user) or getattr(user, "role", None) == User.Role.OPERATOR:
        return base_qs
    return base_qs.filter(uploaded_by=user)
