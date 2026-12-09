from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Custom user model untuk pegawai pengguna aplikasi B-Doc.

    Tetap mewarisi seluruh sistem autentikasi, grup, dan permission bawaan Django.
    """

    class Role(models.TextChoices):
        ADMIN = "admin", "Administrator"
        OPERATOR = "operator", "Operator Dokumen"
        STAFF = "staff", "Pegawai"

    employee_id = models.CharField(
        "NPP / ID Pegawai",
        max_length=30,
        unique=True,
        blank=True,
        null=True,
        help_text="Nomor Pokok Pegawai atau identitas internal (opsional).",
    )
    department = models.CharField(
        "Unit Kerja / Bidang",
        max_length=100,
        blank=True,
    )
    role = models.CharField(
        "Peran",
        max_length=30,
        choices=Role.choices,
        default=Role.STAFF,
    )

    class Meta:
        verbose_name = "Pengguna"
        verbose_name_plural = "Daftar Pengguna"
        ordering = ["username"]

    def clean(self) -> None:
        """Pastikan employee_id kosong disimpan sebagai NULL agar tidak bentrok constraint UNIQUE."""
        super().clean()
        if isinstance(self.employee_id, str) and not self.employee_id.strip():
            self.employee_id = None

    def save(self, *args, **kwargs) -> None:
        if isinstance(self.employee_id, str) and not self.employee_id.strip():
            self.employee_id = None
        super().save(*args, **kwargs)

    def get_display_name(self) -> str:
        """Mengembalikan nama lengkap pegawai atau username jika nama kosong."""
        full_name = self.get_full_name().strip()
        return full_name or self.username

    def __str__(self) -> str:
        return self.get_display_name()
