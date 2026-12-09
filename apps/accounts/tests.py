from django.conf import settings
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


class LoginLogoutTests(TestCase):
    """Pengujian alur autentikasi: login username/email, validasi, manajemen sesi, dan logout."""

    def setUp(self) -> None:
        self.password = "BdocTestPass123!"
        self.user = User.objects.create_user(
            username="rozan",
            email="rozan@bpjs.example.com",
            password=self.password,
            first_name="Rozan",
        )
        self.login_url = reverse("accounts:login")

    def _login(self, username, password=None, **extra):
        data = {"username": username, "password": password or self.password, **extra}
        return self.client.post(self.login_url, data)

    def test_login_with_username(self) -> None:
        response = self._login("rozan")
        self.assertRedirects(response, reverse("dashboard:index"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_login_with_username_case_insensitive(self) -> None:
        response = self._login("ROZAN")
        self.assertRedirects(response, reverse("dashboard:index"))

    def test_login_with_email(self) -> None:
        response = self._login("Rozan@BPJS.example.com")
        self.assertRedirects(response, reverse("dashboard:index"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), self.user.pk)

    def test_login_with_duplicate_email_is_rejected(self) -> None:
        User.objects.create_user(username="lain", email="rozan@bpjs.example.com", password=self.password)
        response = self._login("rozan@bpjs.example.com")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)
        # Tetap bisa masuk dengan username.
        self.assertRedirects(self._login("rozan"), reverse("dashboard:index"))

    def test_wrong_password_shows_error(self) -> None:
        response = self._login("rozan", "salah-password")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Username/email atau kata sandi tidak sesuai")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_unknown_user_shows_same_error(self) -> None:
        response = self._login("tidak_ada")
        self.assertContains(response, "Username/email atau kata sandi tidak sesuai")

    def test_empty_fields_show_required_errors(self) -> None:
        response = self.client.post(self.login_url, {"username": "", "password": ""})
        self.assertContains(response, "Username atau email wajib diisi.")
        self.assertContains(response, "Kata sandi wajib diisi.")

    def test_inactive_user_gets_specific_message(self) -> None:
        self.user.is_active = False
        self.user.save()
        response = self._login("rozan")
        self.assertContains(response, "Akun Anda sedang dinonaktifkan")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_inactive_user_wrong_password_gets_generic_message(self) -> None:
        self.user.is_active = False
        self.user.save()
        response = self._login("rozan", "salah-password")
        self.assertNotContains(response, "dinonaktifkan")
        self.assertContains(response, "Username/email atau kata sandi tidak sesuai")

    def test_session_expires_at_browser_close_without_remember_me(self) -> None:
        self._login("rozan")
        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_remember_me_keeps_session(self) -> None:
        self._login("rozan", remember_me="on")
        session = self.client.session
        self.assertFalse(session.get_expire_at_browser_close())
        self.assertEqual(session.get_expiry_age(), settings.SESSION_COOKIE_AGE)

    def test_login_redirects_to_next_url(self) -> None:
        profile_url = reverse("accounts:profile")
        response = self.client.post(
            f"{self.login_url}?next={profile_url}",
            {"username": "rozan", "password": self.password, "next": profile_url},
        )
        self.assertRedirects(response, profile_url)

    def test_login_rejects_external_next_url(self) -> None:
        response = self.client.post(
            self.login_url,
            {"username": "rozan", "password": self.password, "next": "https://evil.example.com/"},
        )
        self.assertRedirects(response, reverse("dashboard:index"))

    def test_authenticated_user_is_redirected_from_login_page(self) -> None:
        self.client.force_login(self.user)
        response = self.client.get(self.login_url)
        self.assertRedirects(response, reverse("dashboard:index"))

    def test_protected_pages_require_login(self) -> None:
        for name in (
            "dashboard:index",
            "accounts:profile",
            "activity_logs:index",
            "excel_processing:index",
            "document_templates:index",
            "document_generation:index",
            "document_archive:index",
        ):
            url = reverse(name)
            response = self.client.get(url)
            self.assertRedirects(response, f"{self.login_url}?next={url}", msg_prefix=name)

    def test_logout_requires_post_and_clears_session(self) -> None:
        self._login("rozan")
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        response = self.client.post(reverse("accounts:logout"), follow=True)
        self.assertRedirects(response, self.login_url)
        self.assertContains(response, "Anda telah keluar dari sistem.")
        self.assertNotIn("_auth_user_id", self.client.session)
        # Setelah logout, halaman terproteksi tidak bisa diakses lagi.
        self.assertEqual(self.client.get(reverse("dashboard:index")).status_code, 302)

    def test_session_key_rotates_on_login(self) -> None:
        session = self.client.session
        session["anon"] = True
        session.save()
        old_key = session.session_key
        self._login("rozan")
        self.assertNotEqual(self.client.session.session_key, old_key)

    def test_failed_login_is_recorded_in_activity_log(self) -> None:
        from apps.activity_logs.models import ActivityLog

        self._login("rozan", "salah-password")
        log = ActivityLog.objects.get(action="LOGIN_FAILED")
        self.assertIsNone(log.user)
        self.assertIn("rozan", log.description)
        self.assertNotIn("salah-password", log.description)


class ProfileTests(TestCase):
    """Pengujian halaman profil pengguna, pembaruan data, dan perubahan kata sandi."""

    def setUp(self) -> None:
        self.password = "BdocTestPass123!"
        self.user = User.objects.create_user(
            username="pegawai_profil",
            email="profil@bpjs.example.com",
            password=self.password,
            first_name="Andi",
            last_name="Wijaya",
            department="Kepesertaan",
        )
        self.url = reverse("accounts:profile")
        self.client.force_login(self.user)

    def test_update_profile_success_and_logs_activity(self) -> None:
        from apps.activity_logs.models import ActivityLog

        response = self.client.post(
            self.url,
            {
                "form_action": "update_profile",
                "first_name": "Andi Baru",
                "last_name": "Wijaya",
                "email": "ANDI.BARU@bpjs.example.com",
                "department": "Pelayanan",
            },
            follow=True,
        )
        self.assertRedirects(response, self.url)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Andi Baru")
        self.assertEqual(self.user.email, "andi.baru@bpjs.example.com")
        self.assertEqual(self.user.department, "Pelayanan")
        self.assertTrue(ActivityLog.objects.filter(user=self.user, action="PROFILE_UPDATE").exists())

    def test_update_profile_rejects_duplicate_email(self) -> None:
        User.objects.create_user(username="lain", email="dipakai@bpjs.example.com", password=self.password)
        response = self.client.post(
            self.url,
            {
                "form_action": "update_profile",
                "first_name": "Andi",
                "last_name": "Wijaya",
                "email": "dipakai@bpjs.example.com",
                "department": "Pelayanan",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Email ini sudah digunakan oleh akun lain.")

    def test_change_password_keeps_session_and_logs_activity(self) -> None:
        from apps.activity_logs.models import ActivityLog

        new_pw = "NewBdocPass456!"
        response = self.client.post(
            self.url,
            {
                "form_action": "change_password",
                "old_password": self.password,
                "new_password1": new_pw,
                "new_password2": new_pw,
            },
            follow=True,
        )
        self.assertRedirects(response, self.url)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(new_pw))
        # Sesi tetap aktif setelah ganti kata sandi.
        self.assertIn("_auth_user_id", self.client.session)
        self.assertTrue(ActivityLog.objects.filter(user=self.user, action="PASSWORD_CHANGE").exists())

    def test_change_password_rejects_same_password(self) -> None:
        response = self.client.post(
            self.url,
            {
                "form_action": "change_password",
                "old_password": self.password,
                "new_password1": self.password,
                "new_password2": self.password,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Kata sandi baru harus berbeda dari kata sandi lama.")


class UserManagementTests(TestCase):
    """Pengujian manajemen pengguna oleh Administrator dan kontrol hak akses."""

    def setUp(self) -> None:
        self.password = "BdocTestPass123!"
        self.admin = User.objects.create_user(
            username="admin_rozan",
            email="admin@bpjs.example.com",
            password=self.password,
            first_name="Rozan",
            role=User.Role.ADMIN,
        )
        self.staff = User.objects.create_user(
            username="staff_riski",
            email="riski@bpjs.example.com",
            password=self.password,
            first_name="Riski",
            role=User.Role.STAFF,
        )

    def test_non_admin_forbidden_from_user_management(self) -> None:
        self.client.force_login(self.staff)
        for url in (
            reverse("accounts:user_list"),
            reverse("accounts:user_create"),
            reverse("accounts:user_edit", args=[self.staff.pk]),
            reverse("accounts:user_reset_password", args=[self.staff.pk]),
        ):
            self.assertEqual(self.client.get(url).status_code, 403, msg=url)
        self.assertEqual(
            self.client.post(reverse("accounts:user_toggle_active", args=[self.staff.pk])).status_code,
            403,
        )

    def test_admin_can_list_filter_create_edit_toggle_and_reset_password(self) -> None:
        from apps.activity_logs.models import ActivityLog

        self.client.force_login(self.admin)

        # List & filter
        resp_list = self.client.get(reverse("accounts:user_list"), {"q": "riski", "role": "staff"})
        self.assertEqual(resp_list.status_code, 200)
        self.assertContains(resp_list, "staff_riski")
        self.assertNotContains(resp_list, "admin_rozan")

        # Create
        resp_create = self.client.post(
            reverse("accounts:user_create"),
            {
                "username": "yenni_baru",
                "first_name": "Yenni",
                "last_name": "Putri",
                "email": "yenni@bpjs.example.com",
                "employee_id": "NPP-099",
                "department": "Keuangan",
                "role": User.Role.OPERATOR,
                "is_active": "on",
                "password1": "YenniPass123!",
                "password2": "YenniPass123!",
            },
        )
        self.assertRedirects(resp_create, reverse("accounts:user_list"))
        created = User.objects.get(username="yenni_baru")
        self.assertEqual(created.role, User.Role.OPERATOR)
        self.assertTrue(ActivityLog.objects.filter(action="USER_CREATE", user=self.admin).exists())

        # Edit
        resp_edit = self.client.post(
            reverse("accounts:user_edit", args=[created.pk]),
            {
                "username": "yenni_baru",
                "first_name": "Yenni",
                "last_name": "Putri",
                "email": "yenni@bpjs.example.com",
                "employee_id": "NPP-099",
                "department": "SDM",
                "role": User.Role.STAFF,
                "is_active": "on",
            },
        )
        self.assertRedirects(resp_edit, reverse("accounts:user_list"))
        created.refresh_from_db()
        self.assertEqual(created.department, "SDM")
        self.assertEqual(created.role, User.Role.STAFF)
        self.assertTrue(ActivityLog.objects.filter(action="USER_UPDATE", user=self.admin).exists())

        # Toggle active (nonaktifkan & aktifkan lagi)
        self.client.post(reverse("accounts:user_toggle_active", args=[created.pk]))
        created.refresh_from_db()
        self.assertFalse(created.is_active)
        self.assertTrue(ActivityLog.objects.filter(action="USER_DEACTIVATE", user=self.admin).exists())

        self.client.post(reverse("accounts:user_toggle_active", args=[created.pk]))
        created.refresh_from_db()
        self.assertTrue(created.is_active)
        self.assertTrue(ActivityLog.objects.filter(action="USER_ACTIVATE", user=self.admin).exists())

        # Reset password
        resp_pw = self.client.post(
            reverse("accounts:user_reset_password", args=[created.pk]),
            {"new_password1": "ResetPass789!", "new_password2": "ResetPass789!"},
        )
        self.assertRedirects(resp_pw, reverse("accounts:user_list"))
        created.refresh_from_db()
        self.assertTrue(created.check_password("ResetPass789!"))
        self.assertTrue(ActivityLog.objects.filter(action="USER_RESET_PASSWORD", user=self.admin).exists())

    def test_admin_cannot_deactivate_self_or_demote_last_admin(self) -> None:
        self.client.force_login(self.admin)
        self.client.post(reverse("accounts:user_toggle_active", args=[self.admin.pk]))
        self.admin.refresh_from_db()
        self.assertTrue(self.admin.is_active)

        resp_demote = self.client.post(
            reverse("accounts:user_edit", args=[self.admin.pk]),
            {
                "username": self.admin.username,
                "first_name": "Rozan",
                "last_name": "",
                "email": "admin@bpjs.example.com",
                "employee_id": "",
                "department": "",
                "role": User.Role.STAFF,
                "is_active": "on",
            },
        )
        self.assertEqual(resp_demote.status_code, 200)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.role, User.Role.ADMIN)


class PermissionsHelperTests(TestCase):
    """Pengujian helper hak akses lintas modul."""

    def test_can_manage_object_and_filter_owned(self) -> None:
        from apps.activity_logs.models import ActivityLog
        from apps.activity_logs.services import record_activity

        from .permissions import can_manage_object, filter_owned

        admin = User.objects.create_user(username="a1", password="x", role=User.Role.ADMIN)
        u1 = User.objects.create_user(username="u1", password="x", role=User.Role.STAFF)
        u2 = User.objects.create_user(username="u2", password="x", role=User.Role.STAFF)

        self.assertTrue(can_manage_object(admin, u1))
        self.assertTrue(can_manage_object(u1, u1))
        self.assertFalse(can_manage_object(u1, u2))

        log1 = record_activity(user=u1, action="LOGIN", module="accounts")
        record_activity(user=u2, action="LOGIN", module="accounts")

        self.assertEqual(filter_owned(ActivityLog.objects.all(), admin, "user").count(), 2)
        self.assertEqual(list(filter_owned(ActivityLog.objects.all(), u1, "user")), [log1])
