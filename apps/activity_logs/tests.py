from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import ActivityLog

User = get_user_model()


class ActivityLogTests(TestCase):
    """Pengujian dasar pencatatan dan tampilan ActivityLog."""

    def setUp(self) -> None:
        self.password = "BdocTestPass123!"
        self.user = User.objects.create_user(
            username="audit_user",
            password=self.password,
        )

    def test_login_and_logout_create_activity_logs(self) -> None:
        self.client.post(
            reverse("accounts:login"),
            {"username": "audit_user", "password": self.password},
        )
        self.assertTrue(
            ActivityLog.objects.filter(user=self.user, action="LOGIN", module="accounts").exists()
        )

        self.client.post(reverse("accounts:logout"))
        self.assertTrue(
            ActivityLog.objects.filter(user=self.user, action="LOGOUT", module="accounts").exists()
        )

    def test_activity_log_page_renders_for_authenticated_user(self) -> None:
        self.client.force_login(self.user)
        response = self.client.get(reverse("activity_logs:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Log Aktivitas")
