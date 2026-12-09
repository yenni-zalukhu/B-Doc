"""Form input untuk modul Upload Excel & Smart Excel Reader."""

from django import forms

from .services.validators import get_max_upload_size_bytes, validate_excel_file


class ExcelUploadForm(forms.Form):
    """Form unggah file Excel dengan validasi format dan ukuran."""

    file = forms.FileField(
        label="File Excel (.xlsx / .xls)",
        help_text="Pilih atau tarik file Excel berformat .xlsx atau .xls (maksimal 10 MB).",
        widget=forms.ClearableFileInput(
            attrs={
                "class": "d-none",
                "id": "excelFileInput",
                "accept": ".xlsx,.xls,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/vnd.ms-excel",
            }
        ),
    )

    def clean_file(self):
        uploaded_file = self.cleaned_data.get("file")
        validate_excel_file(uploaded_file)
        return uploaded_file

    @property
    def max_upload_mb(self) -> int:
        return get_max_upload_size_bytes() // (1024 * 1024)


class HeaderRowOverrideForm(forms.Form):
    """Form untuk menyesuaikan nomor baris header pada sheet Excel secara manual."""

    sheet_id = forms.IntegerField(widget=forms.HiddenInput())
    header_row = forms.IntegerField(
        label="Baris Header",
        min_value=1,
        widget=forms.NumberInput(
            attrs={
                "class": "form-control form-control-sm",
                "min": "1",
            }
        ),
    )
