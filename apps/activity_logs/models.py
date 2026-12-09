from django.conf import settings
from django.db import models


class ActivityLog(models.Model):
    """Catatan aktivitas dasar pengguna pada sistem B-Doc."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="activity_logs",
        verbose_name="Pengguna",
    )
    action = models.CharField("Aksi", max_length=50)
    module = models.CharField("Modul", max_length=50, blank=True)
    description = models.TextField("Keterangan", blank=True)
    ip_address = models.GenericIPAddressField("Alamat IP", null=True, blank=True)
    created_at = models.DateTimeField("Waktu", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "Log Aktivitas"
        verbose_name_plural = "Daftar Log Aktivitas"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        actor = self.user.username if self.user else "Sistem"
        return f"[{self.action}] {actor} ({self.module or '-'})"

    @property
    def action_label(self) -> str:
        from .constants import ACTION_LABELS

        return ACTION_LABELS.get(self.action, self.action.replace("_", " ").title())

    @property
    def module_label(self) -> str:
        from .constants import MODULE_LABELS

        return MODULE_LABELS.get(self.module, self.module or "-")

    @property
    def action_badge_class(self) -> str:
        from .constants import action_badge_class

        return action_badge_class(self.action)
