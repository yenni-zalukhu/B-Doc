from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class DashboardTests(TestCase):
    """Pengujian dasar akses dan tampilan dashboard B-Doc."""

    def setUp(self) -> None:
        self.user = User.objects.create_user(
            username="operator_uji",
            password="BdocTestPass123!",
            first_name="Siti",
            last_name="Rahma",
        )

    def test_dashboard_requires_login(self) -> None:
        response = self.client.get(reverse("dashboard:index"))
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={reverse('dashboard:index')}")

    def test_dashboard_renders_for_authenticated_user(self) -> None:
        self.client.force_login(self.user)
        response = self.client.get(reverse("dashboard:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Siti Rahma")
        self.assertContains(response, "placeholder")
