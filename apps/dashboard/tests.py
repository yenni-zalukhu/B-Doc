from datetime import datetime
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.activity_logs.constants import Action, Module
from apps.activity_logs.services import record_activity

from .services import build_stat, get_greeting

User = get_user_model()


class DashboardTests(TestCase):
    """Pengujian dashboard dinamis B-Doc."""

    def setUp(self) -> None:
        self.user = User.objects.create_user(
            username="operator_uji",
            password="BdocTestPass123!",
            first_name="Siti",
            last_name="Rahma",
            role=User.Role.STAFF,
        )
        self.admin = User.objects.create_user(
            username="admin_uji",
            password="BdocTestPass123!",
            first_name="Rozan",
            role=User.Role.ADMIN,
        )

    def test_dashboard_requires_login(self) -> None:
        response = self.client.get(reverse("dashboard:index"))
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('dashboard:index')}")

    def test_dashboard_renders_greeting_and_stats_for_staff(self) -> None:
        record_activity(user=self.user, action=Action.LOGIN, module=Module.ACCOUNTS, description="Login Siti")
        record_activity(user=self.admin, action=Action.LOGIN, module=Module.ACCOUNTS, description="Login Admin")

        self.client.force_login(self.user)
        response = self.client.get(reverse("dashboard:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Siti Rahma")
        self.assertContains(response, "File Excel Diproses")
        self.assertContains(response, "Template Surat Aktif")
        self.assertContains(response, "Dokumen Berhasil Dibuat")
        self.assertContains(response, "Arsip Dokumen PDF")
        # Pegawai biasa tidak melihat ringkasan pengguna admin & log milik user lain.
        self.assertNotContains(response, "Total Pengguna")
        self.assertContains(response, "Login Siti")
        self.assertNotContains(response, "Login Admin")

    def test_dashboard_shows_user_summary_and_all_logs_for_admin(self) -> None:
        record_activity(user=self.user, action=Action.LOGIN, module=Module.ACCOUNTS, description="Login Siti")
        self.client.force_login(self.admin)
        response = self.client.get(reverse("dashboard:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Total Pengguna")
        self.assertContains(response, "Login Siti")

    def test_build_stat_handles_missing_and_real_models(self) -> None:
        missing = build_stat(
            {
                "key": "x",
                "title": "X",
                "icon": "bi-x",
                "accent": "primary",
                "model": "excel_processing.ModelBelumAda",
                "filter": {},
                "exclude": {},
                "owner_field": None,
            },
            self.user,
        )
        self.assertFalse(missing["available"])
        self.assertEqual(missing["value"], 0)

        record_activity(user=self.user, action=Action.LOGIN, module=Module.ACCOUNTS)
        real = build_stat(
            {
                "key": "logs",
                "title": "Log Login",
                "icon": "bi-clock",
                "accent": "success",
                "model": "activity_logs.ActivityLog",
                "filter": {"action": Action.LOGIN},
                "exclude": {},
                "owner_field": "user",
            },
            self.user,
        )
        self.assertTrue(real["available"])
        self.assertEqual(real["value"], 1)
        self.assertEqual(real["mine"], 1)

    def test_greeting_by_hour(self) -> None:
        tz = timezone.get_current_timezone()
        with patch("django.utils.timezone.localtime") as mock_local:
            mock_local.return_value = datetime(2026, 12, 9, 8, 0, tzinfo=tz)
            self.assertEqual(get_greeting(), "Selamat pagi")
            mock_local.return_value = datetime(2026, 12, 9, 13, 0, tzinfo=tz)
            self.assertEqual(get_greeting(), "Selamat siang")
            mock_local.return_value = datetime(2026, 12, 9, 16, 0, tzinfo=tz)
            self.assertEqual(get_greeting(), "Selamat sore")
            mock_local.return_value = datetime(2026, 12, 9, 21, 0, tzinfo=tz)
            self.assertEqual(get_greeting(), "Selamat malam")
