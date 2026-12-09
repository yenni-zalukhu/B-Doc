from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .constants import Action, Module
from .models import ActivityLog
from .services import record_activity

User = get_user_model()


class ActivityLogTests(TestCase):
    """Pengujian pencatatan, filter, pagination, dan hak akses ActivityLog."""

    def setUp(self) -> None:
        self.password = "BdocTestPass123!"
        self.user = User.objects.create_user(
            username="audit_user",
            password=self.password,
            role=User.Role.STAFF,
        )
        self.other = User.objects.create_user(
            username="other_user",
            password=self.password,
            role=User.Role.STAFF,
        )
        self.admin = User.objects.create_user(
            username="audit_admin",
            password=self.password,
            role=User.Role.ADMIN,
        )

    def test_login_and_logout_create_activity_logs(self) -> None:
        self.client.post(
            reverse("accounts:login"),
            {"username": "audit_user", "password": self.password},
        )
        self.assertTrue(
            ActivityLog.objects.filter(user=self.user, action=Action.LOGIN, module=Module.ACCOUNTS).exists()
        )

        self.client.post(reverse("accounts:logout"))
        self.assertTrue(
            ActivityLog.objects.filter(user=self.user, action=Action.LOGOUT, module=Module.ACCOUNTS).exists()
        )

    def test_staff_only_sees_own_logs_and_admin_sees_all(self) -> None:
        record_activity(user=self.user, action=Action.UPLOAD_EXCEL, module=Module.EXCEL, description="Milik audit_user")
        record_activity(user=self.other, action=Action.UPLOAD_EXCEL, module=Module.EXCEL, description="Milik other_user")

        self.client.force_login(self.user)
        resp_staff = self.client.get(reverse("activity_logs:index"))
        self.assertEqual(resp_staff.status_code, 200)
        self.assertContains(resp_staff, "Milik audit_user")
        self.assertNotContains(resp_staff, "Milik other_user")

        self.client.force_login(self.admin)
        resp_admin = self.client.get(reverse("activity_logs:index"))
        self.assertContains(resp_admin, "Milik audit_user")
        self.assertContains(resp_admin, "Milik other_user")

    def test_activity_log_filters_and_pagination(self) -> None:
        today = timezone.localdate().isoformat()
        record_activity(user=self.user, action=Action.UPLOAD_EXCEL, module=Module.EXCEL, description="File peserta.xlsx")
        record_activity(user=self.user, action=Action.GENERATE_DOCUMENT, module=Module.GENERATION, description="Surat KPJ")

        self.client.force_login(self.admin)
        resp = self.client.get(
            reverse("activity_logs:index"),
            {"q": "peserta", "module": Module.EXCEL, "action": Action.UPLOAD_EXCEL, "date": today},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "File peserta.xlsx")
        self.assertNotContains(resp, "Surat KPJ")

        # Pagination (20 per halaman)
        for i in range(25):
            record_activity(user=self.user, action=Action.READ_EXCEL, module=Module.EXCEL, description=f"Item {i}")
        page2 = self.client.get(reverse("activity_logs:index"), {"page": 2})
        self.assertEqual(page2.status_code, 200)
        self.assertContains(page2, "Halaman 2 dari")
