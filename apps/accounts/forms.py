from django import forms
from django.contrib.auth import authenticate, get_user_model, password_validation
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm, SetPasswordForm
from django.db import models

from .backends import EmailOrUsernameModelBackend

User = get_user_model()


class BDocAuthenticationForm(AuthenticationForm):
    """Form autentikasi B-Doc menggunakan username atau email serta opsi pengingat sesi."""

    error_messages = {
        "invalid_login": (
            "Username/email atau kata sandi tidak sesuai. "
            "Periksa kembali (huruf besar/kecil pada kata sandi berpengaruh)."
        ),
        "inactive": "Akun Anda sedang dinonaktifkan. Hubungi administrator sistem.",
    }

    username = forms.CharField(
        label="Username atau Email",
        max_length=254,
        error_messages={"required": "Username atau email wajib diisi."},
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Masukkan username atau email",
                "autofocus": True,
                "autocomplete": "username",
            }
        ),
    )
    password = forms.CharField(
        label="Kata Sandi",
        strip=False,
        error_messages={"required": "Kata sandi wajib diisi."},
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "placeholder": "Masukkan kata sandi",
                "autocomplete": "current-password",
            }
        ),
    )
    remember_me = forms.BooleanField(
        label="Ingat saya",
        required=False,
        widget=forms.CheckboxInput(attrs={"class": "form-check-input"}),
    )

    def clean(self):
        username = self.cleaned_data.get("username")
        password = self.cleaned_data.get("password")

        if username and password:
            self.user_cache = authenticate(self.request, username=username, password=password)
            if self.user_cache is None:
                # Tampilkan pesan khusus apabila kredensial valid tetapi status akun nonaktif.
                if EmailOrUsernameModelBackend().find_inactive_user(username, password):
                    raise forms.ValidationError(self.error_messages["inactive"], code="inactive")
                raise self.get_invalid_login_error()
            self.confirm_login_allowed(self.user_cache)

        return self.cleaned_data


# Form profil pengguna dan pembaruan kata sandi




def _bootstrapify(form: forms.BaseForm) -> None:
    """Tambahkan class Bootstrap ke seluruh widget form."""
    for field in form.fields.values():
        widget = field.widget
        if isinstance(widget, forms.CheckboxInput):
            widget.attrs.setdefault("class", "form-check-input")
        elif isinstance(widget, forms.Select):
            widget.attrs.setdefault("class", "form-select")
        else:
            widget.attrs.setdefault("class", "form-control")


class UniqueEmailMixin:
    """Validasi email unik (case-insensitive) agar login via email tidak ambigu."""

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if not email:
            return email
        qs = User.objects.filter(email__iexact=email)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("Email ini sudah digunakan oleh akun lain.")
        return email


class UniqueEmployeeIdMixin:
    def clean_employee_id(self):
        value = (self.cleaned_data.get("employee_id") or "").strip()
        if not value:
            return None
        qs = User.objects.filter(employee_id__iexact=value)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("NPP / ID Pegawai ini sudah terdaftar.")
        return value


class ProfileForm(UniqueEmailMixin, forms.ModelForm):
    """Form edit profil oleh pengguna sendiri (NPP & peran hanya diubah Administrator)."""

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email", "department"]
        labels = {
            "first_name": "Nama Depan",
            "last_name": "Nama Belakang",
            "email": "Email",
            "department": "Unit Kerja / Bidang",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["email"].required = True
        _bootstrapify(self)


class BDocPasswordChangeForm(PasswordChangeForm):
    """Form ubah kata sandi dengan label Bahasa Indonesia & Bootstrap."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["old_password"].label = "Kata Sandi Lama"
        self.fields["new_password1"].label = "Kata Sandi Baru"
        self.fields["new_password2"].label = "Konfirmasi Kata Sandi Baru"
        self.fields["old_password"].widget.attrs.pop("autofocus", None)
        _bootstrapify(self)

    def clean_new_password1(self):
        new = self.cleaned_data.get("new_password1")
        if new and new == self.data.get("old_password"):
            raise forms.ValidationError("Kata sandi baru harus berbeda dari kata sandi lama.")
        return new


# Form manajemen pengguna (Administrator)


class UserCreateForm(UniqueEmailMixin, UniqueEmployeeIdMixin, forms.ModelForm):
    """Form Administrator untuk menambahkan akun pengguna baru."""

    password1 = forms.CharField(label="Kata Sandi", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))
    password2 = forms.CharField(label="Konfirmasi Kata Sandi", strip=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "employee_id", "department", "role", "is_active"]
        labels = {
            "username": "Username",
            "first_name": "Nama Depan",
            "last_name": "Nama Belakang",
            "email": "Email",
            "is_active": "Akun aktif",
        }
        help_texts = {"username": "Huruf, angka, dan @/./+/-/_ saja."}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["first_name"].required = True
        self.fields["email"].required = True
        self.fields["is_active"].initial = True
        _bootstrapify(self)

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError("Username ini sudah digunakan.")
        return username

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "Konfirmasi kata sandi tidak sama.")
        if p1:
            temp_user = User(
                username=cleaned.get("username", ""),
                first_name=cleaned.get("first_name", ""),
                last_name=cleaned.get("last_name", ""),
                email=cleaned.get("email", ""),
            )
            try:
                password_validation.validate_password(p1, temp_user)
            except forms.ValidationError as exc:
                self.add_error("password1", exc)
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])
        if commit:
            user.save()
        return user


class UserUpdateForm(UniqueEmailMixin, UniqueEmployeeIdMixin, forms.ModelForm):
    """Form Administrator untuk mengubah informasi & hak akses pengguna."""

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "employee_id", "department", "role", "is_active"]
        labels = {
            "username": "Username",
            "first_name": "Nama Depan",
            "last_name": "Nama Belakang",
            "email": "Email",
            "is_active": "Akun aktif",
        }

    def __init__(self, *args, acting_user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.acting_user = acting_user
        self.fields["first_name"].required = True
        self.fields["email"].required = True
        _bootstrapify(self)

    def clean_username(self):
        username = self.cleaned_data["username"].strip()
        if User.objects.filter(username__iexact=username).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Username ini sudah digunakan.")
        return username

    def clean(self):
        cleaned = super().clean()
        editing_self = self.acting_user is not None and self.acting_user.pk == self.instance.pk
        if editing_self:
            if cleaned.get("is_active") is False:
                self.add_error("is_active", "Anda tidak dapat menonaktifkan akun Anda sendiri.")
            if cleaned.get("role") and cleaned["role"] != User.Role.ADMIN and not self.instance.is_superuser:
                self.add_error("role", "Anda tidak dapat menurunkan hak akses Anda sendiri.")
        # Pastikan selalu tersisa minimal satu Administrator aktif.
        was_admin = self.instance.role == User.Role.ADMIN and self.instance.is_active
        will_be_admin = cleaned.get("role") == User.Role.ADMIN and cleaned.get("is_active")
        if was_admin and not will_be_admin and not admin_remains_after_change(self.instance):
            raise forms.ValidationError("Harus tersisa minimal satu Administrator aktif.")
        return cleaned


class AdminSetPasswordForm(SetPasswordForm):
    """Reset kata sandi pengguna oleh Administrator."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["new_password1"].label = "Kata Sandi Baru"
        self.fields["new_password2"].label = "Konfirmasi Kata Sandi Baru"
        _bootstrapify(self)


class UserFilterForm(forms.Form):
    q = forms.CharField(label="Cari", required=False, widget=forms.TextInput(attrs={"placeholder": "Nama, username, email, NPP..."}))
    role = forms.ChoiceField(label="Peran", required=False, choices=[("", "Semua peran"), *User.Role.choices])
    status = forms.ChoiceField(
        label="Status",
        required=False,
        choices=[("", "Semua status"), ("active", "Aktif"), ("inactive", "Nonaktif")],
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _bootstrapify(self)


def admin_remains_after_change(user) -> bool:
    """True jika masih ada Administrator aktif lain selain ``user``."""
    return (
        User.objects.filter(is_active=True)
        .filter(models.Q(role=User.Role.ADMIN) | models.Q(is_superuser=True))
        .exclude(pk=user.pk)
        .exists()
    )



