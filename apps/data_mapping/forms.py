"""Django Forms dan FormSet untuk Input Data Manual penerima surat."""

from __future__ import annotations

from django import forms
from django.forms import formset_factory


class ManualRecipientForm(forms.Form):
    """Satu kartu input data perusahaan atau instansi penerima surat."""

    nama_instansi = forms.CharField(
        label="Nama Perusahaan / Instansi",
        max_length=255,
        required=True,
        widget=forms.TextInput(
            attrs={
                "class": "form-control manual-name-input",
                "placeholder": "Masukkan nama perusahaan atau instansi",
            }
        ),
        error_messages={
            "required": "Nama perusahaan atau instansi wajib diisi.",
        },
    )
    alamat = forms.CharField(
        label="Alamat Lengkap",
        required=True,
        widget=forms.Textarea(
            attrs={
                "class": "form-control manual-address-input",
                "rows": 2,
                "placeholder": "Masukkan alamat lengkap perusahaan atau instansi",
            }
        ),
        error_messages={
            "required": "Alamat lengkap perusahaan atau instansi wajib diisi.",
        },
    )

    def clean_nama_instansi(self) -> str:
        value = (self.cleaned_data.get("nama_instansi") or "").strip()
        if not value:
            raise forms.ValidationError("Nama perusahaan atau instansi tidak boleh kosong.")
        return value

    def clean_alamat(self) -> str:
        value = (self.cleaned_data.get("alamat") or "").strip()
        if not value:
            raise forms.ValidationError("Alamat lengkap tidak boleh kosong.")
        return value


ManualRecipientFormSet = formset_factory(
    ManualRecipientForm,
    extra=0,
    min_num=1,
    validate_min=True,
    can_delete=True,
)
