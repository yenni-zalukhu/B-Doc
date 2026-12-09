"""Konstanta kode aktivitas dan modul standar untuk sistem Log Aktivitas B-Doc.

Setiap modul disarankan menggunakan konstanta pada file ini saat memanggil
``record_activity`` agar penamaan, label, dan filter log tetap konsisten.
"""


class Action:
    # Modul Akun & Autentikasi
    LOGIN = "LOGIN"
    LOGOUT = "LOGOUT"
    LOGIN_FAILED = "LOGIN_FAILED"
    PROFILE_UPDATE = "PROFILE_UPDATE"
    PASSWORD_CHANGE = "PASSWORD_CHANGE"
    USER_CREATE = "USER_CREATE"
    USER_UPDATE = "USER_UPDATE"
    USER_ACTIVATE = "USER_ACTIVATE"
    USER_DEACTIVATE = "USER_DEACTIVATE"
    USER_RESET_PASSWORD = "USER_RESET_PASSWORD"

    # Modul Pengolahan Excel
    UPLOAD_EXCEL = "UPLOAD_EXCEL"
    READ_EXCEL = "READ_EXCEL"
    DELETE_EXCEL = "DELETE_EXCEL"

    # Modul Pemetaan & Validasi Data
    SAVE_MAPPING = "SAVE_MAPPING"
    VALIDATE_DATA = "VALIDATE_DATA"

    # Modul Manajemen Template Surat
    UPLOAD_TEMPLATE = "UPLOAD_TEMPLATE"
    UPDATE_TEMPLATE = "UPDATE_TEMPLATE"
    ACTIVATE_TEMPLATE = "ACTIVATE_TEMPLATE"
    DEACTIVATE_TEMPLATE = "DEACTIVATE_TEMPLATE"
    DELETE_TEMPLATE = "DELETE_TEMPLATE"

    # Modul Pembuatan & Arsip Dokumen
    GENERATE_DOCUMENT = "GENERATE_DOCUMENT"
    DOWNLOAD_DOCUMENT = "DOWNLOAD_DOCUMENT"
    DELETE_DOCUMENT = "DELETE_DOCUMENT"


class Module:
    ACCOUNTS = "accounts"
    EXCEL = "excel_processing"
    MAPPING = "data_mapping"
    TEMPLATES = "document_templates"
    GENERATION = "document_generation"
    ARCHIVE = "document_archive"


ACTION_LABELS = {
    Action.LOGIN: "Login",
    Action.LOGOUT: "Logout",
    Action.LOGIN_FAILED: "Login Gagal",
    Action.PROFILE_UPDATE: "Ubah Profil",
    Action.PASSWORD_CHANGE: "Ubah Kata Sandi",
    Action.USER_CREATE: "Tambah Pengguna",
    Action.USER_UPDATE: "Ubah Pengguna",
    Action.USER_ACTIVATE: "Aktifkan Pengguna",
    Action.USER_DEACTIVATE: "Nonaktifkan Pengguna",
    Action.USER_RESET_PASSWORD: "Reset Kata Sandi",
    Action.UPLOAD_EXCEL: "Upload Excel",
    Action.READ_EXCEL: "Baca Excel",
    Action.DELETE_EXCEL: "Hapus Excel",
    Action.SAVE_MAPPING: "Simpan Mapping",
    Action.VALIDATE_DATA: "Validasi Data",
    Action.UPLOAD_TEMPLATE: "Upload Template",
    Action.UPDATE_TEMPLATE: "Perbarui Template",
    Action.ACTIVATE_TEMPLATE: "Aktifkan Template",
    Action.DEACTIVATE_TEMPLATE: "Nonaktifkan Template",
    Action.DELETE_TEMPLATE: "Hapus Template",
    Action.GENERATE_DOCUMENT: "Generate Dokumen",
    Action.DOWNLOAD_DOCUMENT: "Download Dokumen",
    Action.DELETE_DOCUMENT: "Hapus Dokumen",
}

MODULE_LABELS = {
    Module.ACCOUNTS: "Akun & Autentikasi",
    Module.EXCEL: "Pengolahan Excel",
    Module.MAPPING: "Mapping & Validasi",
    Module.TEMPLATES: "Template Surat",
    Module.GENERATION: "Generate Dokumen",
    Module.ARCHIVE: "Arsip Dokumen",
}

# Warna badge Bootstrap per kategori aksi.
_DANGER = {Action.LOGIN_FAILED, Action.USER_DEACTIVATE, Action.DELETE_EXCEL,
           Action.DELETE_TEMPLATE, Action.DELETE_DOCUMENT, Action.DEACTIVATE_TEMPLATE}
_SUCCESS = {Action.LOGIN, Action.USER_CREATE, Action.USER_ACTIVATE, Action.UPLOAD_EXCEL,
            Action.UPLOAD_TEMPLATE, Action.ACTIVATE_TEMPLATE, Action.GENERATE_DOCUMENT}
_WARNING = {Action.PASSWORD_CHANGE, Action.USER_RESET_PASSWORD}


def action_badge_class(action: str) -> str:
    if action in _DANGER:
        return "bg-danger-subtle text-danger-emphasis border border-danger-subtle"
    if action in _SUCCESS:
        return "bg-success-subtle text-success-emphasis border border-success-subtle"
    if action in _WARNING:
        return "bg-warning-subtle text-warning-emphasis border border-warning-subtle"
    return "bg-light text-dark border"
