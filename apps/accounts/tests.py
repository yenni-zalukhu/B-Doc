from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class AccountsFoundationTests(TestCase):
    """Pengujian dasar autentikasi dan custom user model B-Doc."""

    def setUp(self) -> None:
        self.password = "BdocTestPass123!"
        self.user = User.objects.create_user(
            username="pegawai_uji",
            email="pegawai@example.com",
            password=self.password,
            first_name="Budi",
            last_name="Santoso",
            employee_id="NPP-001",
            department="Pelayanan",
            role=User.Role.STAFF,
        )

    def test_custom_user_display_name(self) -> None:
        self.assertEqual(self.user.get_display_name(), "Budi Santoso")
        self.assertEqual(str(self.user), "Budi Santoso")

    def test_multiple_users_with_blank_employee_id(self) -> None:
        user_a = User.objects.create_user(username="tanpa_npp_1", password=self.password, employee_id="")
        user_b = User.objects.create_user(username="tanpa_npp_2", password=self.password, employee_id="   ")
        self.assertIsNone(user_a.employee_id)
        self.assertIsNone(user_b.employee_id)

    def test_login_page_renders(self) -> None:
        response = self.client.get(reverse("accounts:login"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "B-Doc")

    def test_login_and_logout_flow(self) -> None:
        login_response = self.client.post(
            reverse("accounts:login"),
            {"username": "pegawai_uji", "password": self.password},
        )
        self.assertRedirects(login_response, reverse("dashboard:index"))

        profile_response = self.client.get(reverse("accounts:profile"))
        self.assertEqual(profile_response.status_code, 200)
        self.assertContains(profile_response, "NPP-001")

        logout_response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(logout_response, reverse("accounts:login"))
