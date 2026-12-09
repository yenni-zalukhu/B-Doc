from django import forms
from django.contrib.auth.forms import AuthenticationForm


class BDocAuthenticationForm(AuthenticationForm):
    """Form login dengan styling Bootstrap 5 untuk aplikasi B-Doc."""

    username = forms.CharField(
        label="Username",
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "placeholder": "Masukkan username",
                "autofocus": True,
                "autocomplete": "username",
            }
        ),
    )
    password = forms.CharField(
        label="Kata Sandi",
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "placeholder": "Masukkan kata sandi",
                "autocomplete": "current-password",
            }
        ),
    )
