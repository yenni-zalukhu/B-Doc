"""Backend autentikasi kustom B-Doc yang mendukung login melalui username atau email."""

from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q

UserModel = get_user_model()


class EmailOrUsernameModelBackend(ModelBackend):
    """Mengizinkan pengguna masuk dengan username atau alamat email.

    - Pencocokan username dan email bersifat case-insensitive.
    - Jika satu email dipakai oleh lebih dari satu akun, login via email ditolak
      (pengguna harus memakai username) agar tidak salah akun.
    - Akun nonaktif tetap ditolak oleh ``user_can_authenticate`` bawaan Django.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(UserModel.USERNAME_FIELD)
        if not username or password is None:
            return None

        identifier = username.strip()
        lookup = Q(username__iexact=identifier)
        if "@" in identifier:
            lookup |= Q(email__iexact=identifier)
        candidates = list(UserModel._default_manager.filter(lookup)[:3])

        # Prioritaskan kecocokan username persis, lalu email yang unik.
        user = next((u for u in candidates if u.username.lower() == identifier.lower()), None)
        if user is None:
            email_matches = [u for u in candidates if (u.email or "").lower() == identifier.lower()]
            if len(email_matches) == 1:
                user = email_matches[0]

        if user is None:
            # Jalankan hasher agar waktu respons sama (mitigasi timing attack / enumerasi user).
            UserModel().set_password(password)
            return None

        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None

    def find_inactive_user(self, username: str, password: str):
        """Mencari akun nonaktif dengan kredensial valid untuk menampilkan pesan error yang sesuai."""
        identifier = (username or "").strip()
        if not identifier or not password:
            return None
        matches = list(
            UserModel._default_manager.filter(
                Q(username__iexact=identifier) | Q(email__iexact=identifier),
                is_active=False,
            )[:2]
        )
        if len(matches) == 1 and matches[0].check_password(password):
            return matches[0]
        return None
