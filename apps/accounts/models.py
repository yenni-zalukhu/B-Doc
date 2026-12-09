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

    @property
    def is_administrator(self) -> bool:
        """True jika pengguna berhak atas fitur Administrator B-Doc.

        Gunakan properti ini (bukan ``is_staff``) untuk pengecekan hak akses di seluruh modul.
        """
        return bool(self.is_active and (self.is_superuser or self.role == self.Role.ADMIN))

    @property
    def initials(self) -> str:
        """Inisial nama untuk avatar (maks. 2 huruf)."""
        parts = self.get_display_name().split()
        return "".join(p[0] for p in parts[:2]).upper() or self.username[:1].upper()

    def __str__(self) -> str:
        return self.get_display_name()
