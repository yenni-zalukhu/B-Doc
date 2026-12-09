from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()


class ExcelProcessingPlaceholderTests(TestCase):
    """Pengujian dasar akses route modul Excel Processing."""

    def test_requires_login_and_renders_placeholder(self) -> None:
        url = reverse("excel_processing:index")
        self.assertEqual(self.client.get(url).status_code, 302)

        user = User.objects.create_user(username="excel_user", password="BdocTestPass123!")
        self.client.force_login(user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Excel Processing")
