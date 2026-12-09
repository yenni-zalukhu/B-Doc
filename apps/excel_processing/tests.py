"""Unit & integration test lengkap untuk modul Upload Excel & Smart Excel Reader (Riski)."""

from __future__ import annotations

import datetime as dt
import io
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import openpyxl
import xlrd
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User as AccountUser
from apps.activity_logs.models import ActivityLog
from apps.excel_processing.models import ExcelUpload
from apps.excel_processing.services import (
    get_parsed_excel_payload,
    get_ready_uploads_for_mapping,
    iter_sheet_rows,
)
from apps.excel_processing.services.validators import XLS_OLE_SIGNATURE

User = get_user_model()


def build_xlsx_bytes(sheets_spec: list[tuple[str, list[list[object]], list[str] | None]]) -> bytes:
    """Membuat file .xlsx di memori untuk kebutuhan pengujian."""
    wb = openpyxl.Workbook()
    default_ws = wb.active
    assert default_ws is not None
    for idx, (title, rows, merge_ranges) in enumerate(sheets_spec):
        ws = default_ws if idx == 0 else wb.create_sheet()
        ws.title = title
        for row_data in rows:
            ws.append(row_data)
        if merge_ranges:
            for cell_range in merge_ranges:
                ws.merge_cells(cell_range)

    buffer = io.BytesIO()
    wb.save(buffer)
    wb.close()
    return buffer.getvalue()


class ExcelProcessingModuleTests(TestCase):
    """Pengujian menyeluruh fitur Upload, Smart Excel Reader, Preview, Riwayat, Hak Akses, dan Integrasi."""

    def setUp(self) -> None:
        self.temp_media_dir = tempfile.mkdtemp(prefix="bdoc_test_media_")
        self.media_override = override_settings(MEDIA_ROOT=self.temp_media_dir)
        self.media_override.enable()

        self.staff_a = User.objects.create_user(
            username="staff_a",
            password="BdocTestPass123!",
            first_name="Riski",
            role=AccountUser.Role.STAFF,
        )
        self.staff_b = User.objects.create_user(
            username="staff_b",
            password="BdocTestPass123!",
            first_name="Budi",
            role=AccountUser.Role.STAFF,
        )
        self.operator = User.objects.create_user(
            username="operator_1",
            password="BdocTestPass123!",
            first_name="Yenni",
            role=AccountUser.Role.OPERATOR,
        )
        self.admin_user = User.objects.create_user(
            username="admin_1",
            password="BdocTestPass123!",
            first_name="Rozan",
            role=AccountUser.Role.ADMIN,
        )

    def tearDown(self) -> None:
        self.media_override.disable()
        shutil.rmtree(self.temp_media_dir, ignore_errors=True)

    def _upload_sample_xlsx(self, user, filename: str = "data_perusahaan.xlsx"):
        content = build_xlsx_bytes(
            [
                (
                    "Ringkasan",
                    [
                        ["Catatan", "Nilai"],
                        ["Total Cabang", 1],
                    ],
                    None,
                ),
                (
                    "Data Perusahaan",
                    [
                        ["BPJS KETENAGAKERJAAN CABANG MEDAN KOTA", None, None, None],
                        ["LAPORAN KUNJUNGAN PERUSAHAAN", None, None, None],
                        [None, None, None, None],
                        ["No", "Nama Perusahaan", "Jumlah Tenaga Kerja", "Tanggal Kunjungan"],
                        [1, "PT Maju Jaya", 25, dt.date(2026, 7, 30)],
                        [2, "CV Sejahtera", 12, dt.date(2026, 8, 1)],
                    ],
                    ["A1:D1", "A2:D2"],
                ),
            ]
        )
        self.client.force_login(user)
        uploaded = SimpleUploadedFile(
            filename,
            content,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        return self.client.post(reverse("excel_processing:index"), {"file": uploaded})

    def test_requires_login_and_renders_upload_page(self) -> None:
        url = reverse("excel_processing:index")
        self.assertEqual(self.client.get(url).status_code, 302)

        self.client.force_login(self.staff_a)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Upload &amp; Smart Excel Reader")
        self.assertContains(response, "excelDropzone")

    def test_upload_validation_rejects_invalid_extension_empty_size_and_fake_xlsx(self) -> None:
        self.client.force_login(self.staff_a)
        url = reverse("excel_processing:index")

        # 1. Ekstensi salah
        txt_file = SimpleUploadedFile("catatan.txt", b"hello world", content_type="text/plain")
        resp_ext = self.client.post(url, {"file": txt_file})
        self.assertEqual(resp_ext.status_code, 200)
        self.assertContains(resp_ext, "Format file tidak didukung")

        # 2. File kosong
        empty_file = SimpleUploadedFile("kosong.xlsx", b"")
        resp_empty = self.client.post(url, {"file": empty_file})
        self.assertEqual(resp_empty.status_code, 200)
        self.assertContains(resp_empty, "kosong")

        # 3. File teks yang di-rename menjadi .xlsx
        fake_xlsx = SimpleUploadedFile("palsu.xlsx", b"ini bukan zip excel")
        resp_fake = self.client.post(url, {"file": fake_xlsx})
        self.assertEqual(resp_fake.status_code, 200)
        self.assertContains(resp_fake, "tidak valid")

        # 4. Ukuran melebihi batas
        with override_settings(BDOC_EXCEL_MAX_UPLOAD_MB=1):
            big_payload = b"PK\x03\x04" + (b"0" * (1024 * 1024 + 50))
            big_file = SimpleUploadedFile("besar.xlsx", big_payload)
            resp_big = self.client.post(url, {"file": big_file})
            self.assertEqual(resp_big.status_code, 200)
            self.assertContains(resp_big, "melebihi batas maksimal 1 MB")

        self.assertEqual(ExcelUpload.objects.count(), 0)

    def test_smart_excel_reader_detects_sheets_and_non_first_row_header(self) -> None:
        response = self._upload_sample_xlsx(self.staff_a)
        upload = ExcelUpload.objects.get()
        self.assertRedirects(response, reverse("excel_processing:detail", kwargs={"pk": upload.pk}))

        self.assertEqual(upload.status, ExcelUpload.Status.PARSED)
        self.assertEqual(upload.sheet_count, 2)
        self.assertTrue(Path(upload.file.path).exists())

        sheet_perusahaan = upload.sheets.get(sheet_name="Data Perusahaan")
        self.assertEqual(sheet_perusahaan.detected_header_row, 4)
        self.assertEqual(sheet_perusahaan.header_row, 4)
        self.assertEqual(sheet_perusahaan.total_rows, 6)
        self.assertEqual(sheet_perusahaan.total_columns, 4)
        self.assertEqual(sheet_perusahaan.data_row_count, 2)
        self.assertEqual(
            sheet_perusahaan.column_names,
            ["No", "Nama Perusahaan", "Jumlah Tenaga Kerja", "Tanggal Kunjungan"],
        )

        rows = list(sheet_perusahaan.rows.order_by("row_number"))
        self.assertEqual(rows[0].row_number, 5)
        self.assertEqual(rows[0].data["Nama Perusahaan"], "PT Maju Jaya")
        self.assertEqual(rows[0].data["Jumlah Tenaga Kerja"], 25)
        self.assertEqual(rows[0].data["Tanggal Kunjungan"], "2026-07-30")

        # Pastikan ActivityLog tercatat
        self.assertTrue(
            ActivityLog.objects.filter(
                user=self.staff_a,
                action="EXCEL_UPLOAD",
                module="excel_processing",
            ).exists()
        )

    def test_select_sheet_and_manual_header_override(self) -> None:
        self._upload_sample_xlsx(self.staff_a)
        upload = ExcelUpload.objects.get()
        sheet_data = upload.sheets.get(sheet_name="Data Perusahaan")

        # Pilih sheet kedua sebagai aktif
        select_resp = self.client.post(
            reverse("excel_processing:select_sheet", kwargs={"pk": upload.pk}),
            {"sheet_id": sheet_data.pk},
        )
        self.assertRedirects(select_resp, reverse("excel_processing:detail", kwargs={"pk": upload.pk}))
        upload.refresh_from_db()
        self.assertEqual(upload.selected_sheet_id, sheet_data.pk)

        # Ubah header manual ke baris 5 (baris data pertama jadi header, sisa 1 baris data)
        override_resp = self.client.post(
            reverse("excel_processing:update_header_row", kwargs={"pk": upload.pk}),
            {"sheet_id": sheet_data.pk, "header_row": 5},
        )
        self.assertEqual(override_resp.status_code, 302)
        sheet_data.refresh_from_db()
        self.assertEqual(sheet_data.header_row, 5)
        self.assertEqual(sheet_data.data_row_count, 1)
        self.assertIn("PT Maju Jaya", sheet_data.column_names)

    def test_preview_pagination_and_search(self) -> None:
        rows = [["No", "Nama Perusahaan", "Status"]]
        for i in range(1, 26):
            rows.append([i, f"PT Mitra {i:02d}", "Aktif"])

        content = build_xlsx_bytes([("Peserta", rows, None)])
        self.client.force_login(self.staff_a)
        uploaded = SimpleUploadedFile("banyak_baris.xlsx", content)
        self.client.post(reverse("excel_processing:index"), {"file": uploaded})
        upload = ExcelUpload.objects.get()

        detail_url = reverse("excel_processing:detail", kwargs={"pk": upload.pk})
        page1 = self.client.get(detail_url)
        self.assertEqual(page1.status_code, 200)
        self.assertContains(page1, "PT Mitra 01")
        self.assertNotContains(page1, "PT Mitra 20")

        page2 = self.client.get(f"{detail_url}?page=2&per_page=15")
        self.assertEqual(page2.status_code, 200)
        self.assertContains(page2, "PT Mitra 20")
        self.assertNotContains(page2, "PT Mitra 01")

        search_resp = self.client.get(f"{detail_url}?q=Mitra%2024")
        self.assertEqual(search_resp.status_code, 200)
        self.assertContains(search_resp, "PT Mitra 24")
        self.assertNotContains(search_resp, "PT Mitra 01")

    def test_corrupt_xlsx_records_failed_status(self) -> None:
        self.client.force_login(self.staff_a)
        corrupt = SimpleUploadedFile("rusak.xlsx", b"PK\x03\x04not_a_real_zip_archive")
        resp = self.client.post(reverse("excel_processing:index"), {"file": corrupt})
        upload = ExcelUpload.objects.get()
        self.assertRedirects(resp, reverse("excel_processing:detail", kwargs={"pk": upload.pk}))
        self.assertEqual(upload.status, ExcelUpload.Status.FAILED)
        self.assertTrue(bool(upload.error_message))

        detail_resp = self.client.get(reverse("excel_processing:detail", kwargs={"pk": upload.pk}))
        self.assertContains(detail_resp, "Gagal Dibaca")

    def test_xls_reader_parses_legacy_excel(self) -> None:
        fake_sheet = SimpleNamespace(
            name="SheetXLS",
            nrows=2,
            ncols=3,
            cell=lambda r, c: [
                [
                    SimpleNamespace(ctype=xlrd.XL_CELL_TEXT, value="Nama"),
                    SimpleNamespace(ctype=xlrd.XL_CELL_TEXT, value="Jumlah"),
                    SimpleNamespace(ctype=xlrd.XL_CELL_TEXT, value="Tanggal"),
                ],
                [
                    SimpleNamespace(ctype=xlrd.XL_CELL_TEXT, value="PT Lama"),
                    SimpleNamespace(ctype=xlrd.XL_CELL_NUMBER, value=10.0),
                    SimpleNamespace(ctype=xlrd.XL_CELL_DATE, value=46000.0),
                ],
            ][r][c],
        )
        fake_book = SimpleNamespace(datemode=0, sheets=lambda: [fake_sheet])

        self.client.force_login(self.staff_a)
        xls_file = SimpleUploadedFile("lama.xls", XLS_OLE_SIGNATURE + b"\x00" * 64)
        with (
            patch("apps.excel_processing.services.reader.xlrd.open_workbook", return_value=fake_book),
            patch(
                "apps.excel_processing.services.reader.xlrd.xldate_as_datetime",
                return_value=dt.datetime(2026, 1, 15, 0, 0),
            ),
        ):
            self.client.post(reverse("excel_processing:index"), {"file": xls_file})

        upload = ExcelUpload.objects.get()
        self.assertEqual(upload.status, ExcelUpload.Status.PARSED)
        sheet = upload.active_sheet
        self.assertIsNotNone(sheet)
        assert sheet is not None
        self.assertEqual(sheet.sheet_name, "SheetXLS")
        row = sheet.rows.get()
        self.assertEqual(row.data["Nama"], "PT Lama")
        self.assertEqual(row.data["Jumlah"], 10)
        self.assertEqual(row.data["Tanggal"], "2026-01-15")

    def test_history_and_access_control_permissions(self) -> None:
        self._upload_sample_xlsx(self.staff_a, filename="milik_riski.xlsx")
        upload = ExcelUpload.objects.get()
        saved_path = Path(upload.file.path)
        self.assertTrue(saved_path.exists())

        history_url = reverse("excel_processing:history")
        detail_url = reverse("excel_processing:detail", kwargs={"pk": upload.pk})
        delete_url = reverse("excel_processing:delete", kwargs={"pk": upload.pk})

        # Staff B tidak boleh melihat di riwayat, tidak boleh buka detail, tidak boleh hapus
        self.client.logout()
        self.client.force_login(self.staff_b)
        self.assertNotContains(self.client.get(history_url), "milik_riski.xlsx")
        self.assertEqual(self.client.get(detail_url).status_code, 403)
        self.assertEqual(self.client.post(delete_url).status_code, 403)

        # Operator boleh melihat riwayat & detail, tetapi tidak boleh hapus milik Staff A
        self.client.logout()
        self.client.force_login(self.operator)
        self.assertContains(self.client.get(history_url), "milik_riski.xlsx")
        self.assertEqual(self.client.get(detail_url).status_code, 200)
        self.assertEqual(self.client.post(delete_url).status_code, 403)

        # Admin boleh melihat dan menghapus milik Staff A (termasuk file fisik terhapus)
        self.client.logout()
        self.client.force_login(self.admin_user)
        del_resp = self.client.post(delete_url)
        self.assertRedirects(del_resp, history_url)
        self.assertFalse(ExcelUpload.objects.filter(pk=upload.pk).exists())
        self.assertFalse(saved_path.exists())
        self.assertTrue(
            ActivityLog.objects.filter(
                user=self.admin_user,
                action="EXCEL_DELETE",
                module="excel_processing",
            ).exists()
        )

    def test_integration_payload_service_and_endpoint_for_column_mapping(self) -> None:
        self._upload_sample_xlsx(self.staff_a)
        upload = ExcelUpload.objects.get()
        sheet_data = upload.sheets.get(sheet_name="Data Perusahaan")
        self.client.post(
            reverse("excel_processing:select_sheet", kwargs={"pk": upload.pk}),
            {"sheet_id": sheet_data.pk},
        )

        ready_uploads = list(get_ready_uploads_for_mapping(self.staff_a))
        self.assertEqual(len(ready_uploads), 1)

        payload = get_parsed_excel_payload(upload.pk)
        self.assertEqual(payload["sheet_name"], "Data Perusahaan")
        self.assertEqual(payload["header_row"], 4)
        self.assertEqual(payload["data_row_count"], 2)
        self.assertEqual(payload["columns"][1]["normalized_name"], "nama_perusahaan")
        self.assertEqual(payload["rows"][0]["row_number"], 5)
        self.assertEqual(payload["rows"][0]["data"]["Nama Perusahaan"], "PT Maju Jaya")

        streamed_rows = list(iter_sheet_rows(sheet_data))
        self.assertEqual(len(streamed_rows), 2)

        json_resp = self.client.get(
            reverse("excel_processing:mapping_payload", kwargs={"pk": upload.pk})
        )
        self.assertEqual(json_resp.status_code, 200)
        json_data = json_resp.json()
        self.assertEqual(json_data["sheet_id"], sheet_data.pk)
        self.assertEqual(len(json_data["rows"]), 2)
