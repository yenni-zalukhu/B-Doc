import shutil
import tempfile
import openpyxl
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.data_mapping.models import (
    ColumnMappingItem,
    MappingConfiguration,
    PreparedBatch,
    PreparedRecipientItem,
)
from apps.data_mapping.services import (
    ColumnMatcher,
    CrossFieldRule,
    DataValidationEngine,
    DateRule,
    DuplicateRule,
    FieldDefinition,
    FormatRule,
    MappingConfig,
    MappingEngine,
    ValidationConfig,
    expand_abbreviations,
    normalize_column_name,
)
from apps.excel_processing.models import ExcelUpload

User = get_user_model()


def _create_sample_xlsx_bytes(sheets: dict[str, list[list[object]]]) -> bytes:
    import io

    wb = openpyxl.Workbook()
    first = True
    for sheet_name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(title=sheet_name)
        if first:
            ws.title = sheet_name
            first = False
        for row in rows:
            ws.append(list(row))
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    buf.seek(0)
    return buf.getvalue()


class DataMappingWebInterfaceTests(TestCase):
    """Pengujian antarmuka web Pemetaan Kolom Excel terintegrasi dengan ExcelUpload aktual."""

    def setUp(self) -> None:
        self.temp_media_dir = tempfile.mkdtemp(prefix="bdoc_mapping_media_")
        self.media_override = override_settings(MEDIA_ROOT=self.temp_media_dir)
        self.media_override.enable()

        self.user = User.objects.create_user(username="mapping_user", password="BdocTestPass123!")
        self.other_user = User.objects.create_user(username="other_user", password="BdocTestPass123!")

        content = _create_sample_xlsx_bytes(
            {
                "Data Perusahaan": [
                    ["Nama Badan Usaha", "Alamat Kantor", "No. Daftar", "Email Perusahaan"],
                    ["PT Nusantara Karya", "Jl. Merdeka No. 10, Jakarta", "REG-001", "hrd@nusantara.test"],
                    ["CV Mandiri Sejahtera", "Jl. Sudirman No. 45, Bandung", "REG-002", "admin@mandiri.test"],
                ]
            }
        )
        self.client.force_login(self.user)
        uploaded = SimpleUploadedFile(
            "perusahaan_aktual.xlsx",
            content,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        self.client.post(reverse("excel_processing:index"), {"file": uploaded})
        self.upload = ExcelUpload.objects.get(uploaded_by=self.user)
        self.url = reverse("data_mapping:excel_mapping", kwargs={"upload_id": self.upload.pk})

    def tearDown(self) -> None:
        self.media_override.disable()
        shutil.rmtree(self.temp_media_dir, ignore_errors=True)

    def test_requires_authentication(self) -> None:
        self.client.logout()
        response = self.client.get(self.url)
        self.assertRedirects(response, f"{reverse('accounts:login')}?next={self.url}")

    def test_index_without_upload_shows_empty_state_and_no_mock_data(self) -> None:
        response = self.client.get(reverse("data_mapping:index"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Belum Ada Hasil Pemetaan")
        self.assertNotContains(response, "data_perusahaan_simulasi.xlsx")
        self.assertNotContains(response, "PT Nusantara Karya Simulasi")

    def test_source_select_has_no_duplicate_upload_or_manual_form(self) -> None:
        response = self.client.get(reverse("data_mapping:source_select"))
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'type="file"')
        self.assertContains(response, reverse("excel_processing:index"))
        self.assertContains(response, reverse("data_mapping:manual_entry"))

    def test_cross_user_mapping_access_denied(self) -> None:
        self.client.force_login(self.other_user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 403)

    def test_renders_page_with_actual_excel_and_recommendations(self) -> None:
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Pemetaan Kolom Excel")
        self.assertContains(response, "perusahaan_aktual.xlsx")
        self.assertContains(response, "Data Perusahaan")
        self.assertContains(response, "Nama Badan Usaha")
        self.assertNotContains(response, "data_perusahaan_simulasi.xlsx")
        self.assertFalse(response.context["can_proceed_to_validation"])

    def test_save_mapping_with_manual_override_and_confirm(self) -> None:
        response = self.client.post(
            self.url,
            {
                "action": "save",
                "mapping_0": "nama_instansi",
                "mapping_1": "alamat",
                "mapping_2": "nomor_pendaftaran",
                "mapping_3": "",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["is_saved"])
        self.assertTrue(response.context["can_proceed_to_validation"])

        config = MappingConfiguration.objects.get(
            source_reference=f"excel_upload:{self.upload.pk}",
            sheet_name="Data Perusahaan",
        )
        self.assertTrue(config.is_confirmed)
        self.assertEqual(config.confirmed_by, self.user)

        email_item = ColumnMappingItem.objects.get(configuration=config, excel_header="Email Perusahaan")
        self.assertEqual(email_item.target_field, "")
        self.assertTrue(email_item.is_manual_override)

    def test_unmapped_required_field_keeps_validation_blocked(self) -> None:
        response = self.client.post(
            self.url,
            {
                "action": "save",
                "mapping_0": "",
                "mapping_1": "alamat",
                "mapping_2": "nomor_pendaftaran",
                "mapping_3": "email",
            },
            follow=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["is_saved"])
        self.assertFalse(response.context["can_proceed_to_validation"])
        unmapped_keys = {f.key for f in response.context["unmapped_required_fields"]}
        self.assertIn("nama_instansi", unmapped_keys)

    def test_duplicate_mapping_submission_is_rejected(self) -> None:
        response = self.client.post(
            self.url,
            {
                "action": "save",
                "mapping_0": "nama_instansi",
                "mapping_1": "nama_instansi",
                "mapping_2": "nomor_pendaftaran",
                "mapping_3": "",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(response.context["validation_error"])
        self.assertIn("tidak boleh dipetakan ke lebih dari satu kolom", response.context["validation_error"])
        self.assertEqual(MappingConfiguration.objects.count(), 0)

    def test_invalid_field_submission_is_rejected(self) -> None:
        response = self.client.post(
            self.url,
            {
                "action": "save",
                "mapping_0": "field_tidak_valid",
                "mapping_1": "alamat",
                "mapping_2": "",
                "mapping_3": "",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("tidak valid", response.context["validation_error"])

    def test_reset_and_recommend_restore_initial_recommendations(self) -> None:
        self.client.post(
            self.url,
            {
                "action": "save",
                "mapping_0": "nama_instansi",
                "mapping_1": "alamat",
                "mapping_2": "",
                "mapping_3": "",
            },
        )
        self.assertEqual(MappingConfiguration.objects.count(), 1)

        reset_response = self.client.post(self.url, {"action": "reset"}, follow=True)
        self.assertEqual(reset_response.status_code, 200)
        self.assertEqual(MappingConfiguration.objects.count(), 0)
        self.assertFalse(reset_response.context["is_saved"])

        rec_response = self.client.post(self.url, {"action": "recommend"}, follow=True)
        self.assertEqual(rec_response.status_code, 200)
        self.assertFalse(rec_response.context["is_saved"])

    def test_csrf_protection_enforced(self) -> None:
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.user)
        response = csrf_client.post(self.url, {"action": "reset"})
        self.assertEqual(response.status_code, 403)


class ColumnNormalizationTests(TestCase):
    """Pengujian fungsi normalisasi nama kolom Excel."""

    def test_standard_examples(self) -> None:
        self.assertEqual(normalize_column_name("Nama Badan Usaha"), "nama badan usaha")
        self.assertEqual(normalize_column_name("NAMA_PERUSAHAAN"), "nama perusahaan")
        self.assertEqual(normalize_column_name("No. KPJ"), "no kpj")

    def test_whitespace_punctuation_and_hyphens(self) -> None:
        self.assertEqual(
            normalize_column_name("  Alamat - Kantor / (Pusat)  "),
            "alamat kantor pusat",
        )
        self.assertEqual(normalize_column_name("Tgl._Pendaftaran!!"), "tgl pendaftaran")

    def test_abbreviation_expansion_preserves_meaningful_words(self) -> None:
        self.assertEqual(expand_abbreviations("tgl daftar"), "tanggal daftar")
        self.assertEqual(expand_abbreviations("no kpj"), "nomor kpj")
        self.assertEqual(expand_abbreviations("nama perusahaan"), "nama perusahaan")

    def test_empty_or_invalid_inputs(self) -> None:
        self.assertEqual(normalize_column_name(""), "")
        self.assertEqual(normalize_column_name("   --- ___   "), "")
        self.assertEqual(normalize_column_name(None), "")


class ColumnMatcherTests(TestCase):
    """Pengujian strategi pencocokan exact, synonym, fuzzy, ambiguitas, dan confidence."""

    def setUp(self) -> None:
        self.matcher = ColumnMatcher()

    def test_exact_matching(self) -> None:
        result = self.matcher.match_column("NAMA_PERUSAHAAN")
        self.assertEqual(result.recommended_field, "nama_perusahaan")
        self.assertEqual(result.method, "exact")
        self.assertEqual(result.confidence_score, 100.0)
        self.assertEqual(result.confidence_level, "high")
        self.assertEqual(result.status, "matched")

    def test_synonym_matching_and_abbreviations(self) -> None:
        res_bu = self.matcher.match_column("Nama Badan Usaha")
        self.assertEqual(res_bu.recommended_field, "nama_perusahaan")
        self.assertEqual(res_bu.method, "synonym")
        self.assertEqual(res_bu.confidence_score, 100.0)

        res_kpj = self.matcher.match_column("No. KPJ")
        self.assertEqual(res_kpj.recommended_field, "nomor_pendaftaran")
        self.assertEqual(res_kpj.method, "synonym")
        self.assertEqual(res_kpj.confidence_score, 100.0)

        res_tgl = self.matcher.match_column("Tgl. Daftar")
        self.assertEqual(res_tgl.recommended_field, "tanggal_pendaftaran")
        self.assertEqual(res_tgl.method, "synonym")
        self.assertEqual(res_tgl.confidence_score, 100.0)

    def test_fuzzy_matching_on_misspelled_header(self) -> None:
        result = self.matcher.match_column("Nma Perusahan")
        self.assertEqual(result.recommended_field, "nama_perusahaan")
        self.assertEqual(result.method, "fuzzy")
        self.assertGreaterEqual(result.confidence_score, 85.0)
        self.assertEqual(result.status, "matched")

    def test_low_confidence_requires_manual_review(self) -> None:
        custom_config = MappingConfig(
            high_confidence_threshold=90.0,
            medium_confidence_threshold=75.0,
            min_fuzzy_score=55.0,
        )
        matcher = ColumnMatcher(config=custom_config)
        result = matcher.match_column("Nm Prshn")
        self.assertEqual(result.recommended_field, "nama_perusahaan")
        self.assertEqual(result.method, "fuzzy")
        self.assertLess(result.confidence_score, 75.0)
        self.assertEqual(result.confidence_level, "low")
        self.assertEqual(result.status, "manual_review")

    def test_unmatched_column(self) -> None:
        result = self.matcher.match_column("Jumlah Karyawan Aktif")
        self.assertIsNone(result.recommended_field)
        self.assertEqual(result.method, "unmatched")
        self.assertEqual(result.confidence_score, 0.0)
        self.assertEqual(result.status, "unmatched")
        self.assertEqual(result.candidates, [])

    def test_ambiguous_candidates_marked_for_manual_review(self) -> None:
        result = self.matcher.match_column("BNBA")
        self.assertIsNone(result.recommended_field)
        self.assertEqual(result.method, "ambiguous")
        self.assertEqual(result.status, "manual_review")
        candidate_keys = {c.field_key for c in result.candidates}
        self.assertIn("nama_perusahaan", candidate_keys)
        self.assertIn("alamat_perusahaan", candidate_keys)

    def test_empty_and_invalid_headers(self) -> None:
        for bad_header in ("", "   ", "___", None):
            result = self.matcher.match_column(bad_header)
            self.assertIsNone(result.recommended_field)
            self.assertEqual(result.method, "unmatched")
            self.assertEqual(result.status, "invalid")
            self.assertEqual(result.confidence_score, 0.0)

    def test_configurable_thresholds_validation(self) -> None:
        with self.assertRaises(ValueError):
            MappingConfig(high_confidence_threshold=70.0, medium_confidence_threshold=80.0)


class MappingEngineTests(TestCase):
    """Pengujian simulasi header Excel dan pencegahan duplikasi pemetaan."""

    def test_simulated_excel_headers_expected_mapping(self) -> None:
        headers = [
            "Nama Badan Usaha",
            "Alamat Kantor",
            "No. KPJ",
            "Tgl Pendaftaran",
        ]
        engine = MappingEngine()
        results = engine.map_headers(headers)
        mapping_dict = engine.to_mapping_dict(results)

        self.assertEqual(
            mapping_dict,
            {
                "Nama Badan Usaha": "nama_perusahaan",
                "Alamat Kantor": "alamat_perusahaan",
                "No. KPJ": "nomor_pendaftaran",
                "Tgl Pendaftaran": "tanggal_pendaftaran",
            },
        )
        self.assertTrue(all(r.confidence_score == 100.0 for r in results))
        self.assertTrue(all(r.status == "matched" for r in results))

    def test_duplicate_mapping_prevention(self) -> None:
        headers = [
            "Nama Badan Usaha",  # synonym (100.0)
            "Nama Perusahaan",   # exact (100.0) -> prioritas lebih tinggi dari synonym
        ]
        engine = MappingEngine()
        results = engine.map_headers(headers)

        by_header = {r.original_name: r for r in results}
        self.assertEqual(by_header["Nama Perusahaan"].recommended_field, "nama_perusahaan")
        self.assertEqual(by_header["Nama Perusahaan"].status, "matched")

        self.assertIsNone(by_header["Nama Badan Usaha"].recommended_field)
        self.assertEqual(by_header["Nama Badan Usaha"].status, "manual_review")
        self.assertIn("Konflik pemetaan duplikat", by_header["Nama Badan Usaha"].notes)

    def test_allow_multiple_field_permits_duplicate_assignment(self) -> None:
        custom_fields = (
            FieldDefinition(
                key="catatan",
                label="Catatan",
                synonyms=("Catatan", "Keterangan"),
                allow_multiple=True,
            ),
        )
        engine = MappingEngine(field_definitions=custom_fields)
        results = engine.map_headers(["Catatan", "Keterangan"])
        self.assertEqual(
            engine.to_mapping_dict(results),
            {"Catatan": "catatan", "Keterangan": "catatan"},
        )


class DataValidationEngineTests(TestCase):
    """Pengujian mesin validasi data (Phase 3) dengan skenario sintetis lengkap."""

    def test_valid_records_and_leading_zero_preservation(self) -> None:
        records = [
            {
                "row_number": 2,
                "nama_perusahaan": "PT Nusantara Simulasi",
                "alamat_perusahaan": "Jl. Merdeka Contoh No. 1",
                "nomor_pendaftaran": "00045-KPJ",
                "tanggal_pendaftaran": "25-01-2026",
            },
            {
                "row_number": 3,
                "nama_perusahaan": "PT Nusantara Simulasi",  # Nama sama diperbolehkan jika nomor berbeda
                "alamat_perusahaan": "Jl. Merdeka Contoh No. 2",
                "nomor_pendaftaran": "00046/KPJ",
                "tanggal_pendaftaran": "2026-02-18",
            },
        ]
        engine = DataValidationEngine()
        report = engine.validate_records(records)

        self.assertEqual(report.summary.total_records, 2)
        self.assertEqual(report.summary.valid_records, 2)
        self.assertEqual(report.summary.invalid_records, 0)
        self.assertTrue(all(r.ready_for_generation for r in report.records))
        self.assertEqual(report.records[0].normalized_data["nomor_pendaftaran"], "00045-KPJ")
        self.assertEqual(report.records[0].normalized_data["tanggal_pendaftaran"], "2026-01-25")
        self.assertEqual(report.records[1].normalized_data["tanggal_pendaftaran"], "2026-02-18")
        # Pastikan data sumber asli tidak termodifikasi
        self.assertEqual(records[0]["tanggal_pendaftaran"], "25-01-2026")

    def test_missing_keys_and_empty_values(self) -> None:
        records = [
            {
                "row_number": 2,
                "nama_perusahaan": "",
                "alamat_perusahaan": "   ",
                # nomor_pendaftaran sengaja tidak ada (missing key)
                "tanggal_pendaftaran": "-",  # empty marker
            }
        ]
        engine = DataValidationEngine()
        report = engine.validate_records(records)

        self.assertEqual(report.summary.valid_records, 0)
        self.assertEqual(report.summary.invalid_records, 1)
        rec = report.records[0]
        self.assertFalse(rec.ready_for_generation)
        error_fields = {err.field: err.error_code for err in rec.errors}
        self.assertEqual(error_fields["nama_perusahaan"], "REQUIRED_FIELD_EMPTY")
        self.assertEqual(error_fields["alamat_perusahaan"], "REQUIRED_FIELD_EMPTY")
        self.assertEqual(error_fields["nomor_pendaftaran"], "REQUIRED_FIELD_EMPTY")
        self.assertEqual(error_fields["tanggal_pendaftaran"], "REQUIRED_FIELD_EMPTY")

    def test_invalid_and_impossible_dates(self) -> None:
        records = [
            {
                "row_number": 4,
                "nama_perusahaan": "CV Demo Uji",
                "alamat_perusahaan": "Jl. Uji No. 4",
                "nomor_pendaftaran": "REG-004",
                "tanggal_pendaftaran": "30-02-2026",
            },
            {
                "row_number": 5,
                "nama_perusahaan": "CV Demo Uji 2",
                "alamat_perusahaan": "Jl. Uji No. 5",
                "nomor_pendaftaran": "REG-005",
                "tanggal_pendaftaran": "bukan-tanggal",
            },
        ]
        engine = DataValidationEngine()
        report = engine.validate_records(records)

        self.assertEqual(report.summary.invalid_records, 2)
        self.assertEqual(report.records[0].errors[0].error_code, "INVALID_DATE_VALUE")
        self.assertEqual(report.records[1].errors[0].error_code, "INVALID_DATE_VALUE")
        # Nilai asli tetap dipertahankan untuk pelaporan
        self.assertEqual(report.records[0].errors[0].original_value, "30-02-2026")

    def test_ambiguous_date_rejected_unless_explicit_rule_configured(self) -> None:
        records = [
            {
                "row_number": 2,
                "nama_perusahaan": "PT Ambigu Contoh",
                "alamat_perusahaan": "Jl. Contoh No. 9",
                "nomor_pendaftaran": "REG-009",
                "tanggal_pendaftaran": "05/06/2026",
            }
        ]
        default_report = DataValidationEngine().validate_records(records)
        self.assertEqual(default_report.summary.invalid_records, 1)
        self.assertEqual(default_report.records[0].errors[0].error_code, "AMBIGUOUS_DATE_FORMAT")

        explicit_config = ValidationConfig(
            date_rules={"tanggal_pendaftaran": DateRule(explicit_format="%d/%m/%Y")}
        )
        explicit_report = DataValidationEngine(config=explicit_config).validate_records(records)
        self.assertEqual(explicit_report.summary.valid_records, 1)
        self.assertEqual(
            explicit_report.records[0].normalized_data["tanggal_pendaftaran"],
            "2026-06-05",
        )

    def test_invalid_registration_format_and_multiple_errors_per_record(self) -> None:
        records = [
            {
                "row_number": 6,
                "nama_perusahaan": None,
                "alamat_perusahaan": "Jl. Contoh No. 6",
                "nomor_pendaftaran": "A@",  # Terlalu pendek & karakter tidak diizinkan
                "tanggal_pendaftaran": "99/99/2026",
            }
        ]
        engine = DataValidationEngine()
        report = engine.validate_records(records)

        rec = report.records[0]
        self.assertEqual(rec.status, "invalid")
        self.assertFalse(rec.ready_for_generation)
        codes = {e.error_code for e in rec.errors}
        self.assertIn("REQUIRED_FIELD_EMPTY", codes)
        self.assertIn("INVALID_REGISTRATION_FORMAT", codes)
        self.assertIn("INVALID_DATE_VALUE", codes)

    def test_duplicate_detection_preserves_all_records_and_reports_rows(self) -> None:
        records = [
            {
                "row_number": 2,
                "nama_perusahaan": "PT Satu Simulasi",
                "alamat_perusahaan": "Jl. Satu",
                "nomor_pendaftaran": "00123",
                "tanggal_pendaftaran": "2026-01-10",
            },
            {
                "row_number": 3,
                "nama_perusahaan": "PT Dua Simulasi",
                "alamat_perusahaan": "Jl. Dua",
                "nomor_pendaftaran": "00999",
                "tanggal_pendaftaran": "2026-01-11",
            },
            {
                "row_number": 7,
                "nama_perusahaan": "PT Tiga Simulasi",
                "alamat_perusahaan": "Jl. Tiga",
                "nomor_pendaftaran": "00123",  # Duplikat dengan baris 2
                "tanggal_pendaftaran": "2026-01-12",
            },
        ]
        engine = DataValidationEngine()
        report = engine.validate_records(records)

        self.assertEqual(report.summary.total_records, 3)
        self.assertEqual(report.summary.valid_records, 1)
        self.assertEqual(report.summary.invalid_records, 2)
        self.assertEqual(report.summary.total_records, report.summary.valid_records + report.summary.invalid_records)

        # Tidak ada record yang dihapus
        self.assertEqual(len(report.records), 3)
        self.assertEqual(report.records[0].status, "invalid")
        self.assertEqual(report.records[1].status, "valid")
        self.assertEqual(report.records[2].status, "invalid")
        self.assertEqual(report.records[0].errors[0].error_code, "DUPLICATE_REGISTRATION_NUMBER")
        self.assertIn("2, 7", report.records[0].errors[0].message)
        self.assertIn("2, 7", report.records[2].errors[0].message)

    def test_configurable_cross_field_consistency_rule(self) -> None:
        config = ValidationConfig(
            required_fields=("nama_perusahaan",),
            date_rules={
                "tanggal_pendaftaran": DateRule(),
                "tanggal_berakhir": DateRule(),
            },
            format_rules={},
            duplicate_rules=(),
            cross_field_rules=(
                CrossFieldRule(
                    field="tanggal_berakhir",
                    error_code="DATE_ORDER_INVALID",
                    message="Tanggal berakhir tidak boleh lebih awal dari tanggal pendaftaran.",
                    validator=lambda rec: (
                        not rec.get("tanggal_berakhir")
                        or not rec.get("tanggal_pendaftaran")
                        or rec["tanggal_berakhir"] >= rec["tanggal_pendaftaran"]
                    ),
                ),
            ),
        )
        engine = DataValidationEngine(config=config)
        report = engine.validate_records(
            [
                {
                    "row_number": 2,
                    "nama_perusahaan": "PT Konsisten Uji",
                    "tanggal_pendaftaran": "2026-05-10",
                    "tanggal_berakhir": "2026-05-01",
                }
            ]
        )
        self.assertEqual(report.summary.invalid_records, 1)
        self.assertEqual(report.records[0].errors[0].error_code, "DATE_ORDER_INVALID")



# ==============================================================================
# PHASE 4 — DUAL DATA INPUT, SMART HEADER DETECTION & UNIFIED DATA PREPARATION
# ==============================================================================

import io
import tempfile
import openpyxl
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from apps.data_mapping.services import (
    RECIPIENT_FIELD_DEFINITIONS,
    detect_excel_headers,
    get_confidence_category,
    get_prepared_data_for_generation,
    prepare_unified_dataset,
    validate_recipient_records,
)


def _build_xlsx_bytes(sheets: dict[str, list[list[object]]]) -> bytes:
    wb = openpyxl.Workbook()
    first = True
    for sheet_name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(title=sheet_name)
        if first:
            ws.title = sheet_name
            first = False
        for row in rows:
            ws.append(list(row))
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()


class DualDataInputAndPreparationTests(TestCase):
    """Automated tests covering Dual Data Input, Header Detection, Mapping, Preview, Validation, and Unified Preparation."""

    def setUp(self) -> None:
        self.temp_media_dir = tempfile.mkdtemp(prefix="bdoc_dual_media_")
        self.media_override = override_settings(MEDIA_ROOT=self.temp_media_dir)
        self.media_override.enable()

        self.user = User.objects.create_user(
            username="yenni_tester",
            email="yenni@example.test",
            password="StrongPassword123!",
        )
        self.client.force_login(self.user)

    def tearDown(self) -> None:
        self.media_override.disable()
        shutil.rmtree(self.temp_media_dir, ignore_errors=True)

    def _create_jakon_like_workbook(self) -> bytes:
        rows: list[list[object]] = [
            ["LAPORAN DATA BNBA KONSTRUKSI"],
            ["Periode: 2026"],
            ["Kantor Cabang: Simulasi"],
            [""],
            ["Catatan: Data Uji Sintetis"],
            [""],
            [""],
            [""],
            ["Daftar Badan Usaha / Instansi"],
            ["No", "Kode", "Nama BNBA", "Alamat", "Wilayah"],
            [1, "K001", "SMKS SANTO PAULUS", "SETIA KAWAN RAYA NO. 39-41", "Medan"],
            [2, "K002", "SMKS TAMAN SISWA", "Jl. Ds. Mlaka kec.Jrengik", "Sampang"],
            [3, "K003", "SMKS PRAYATNA 1", "JL. LETDA SUJONO NO. 403 MEDAN", "Medan"],
        ]
        return _build_xlsx_bytes({"Ringkasan": [["Info", "Ringkasan"]], "GTK": rows})

    def test_header_detection_row_1(self) -> None:
        content = _build_xlsx_bytes(
            {
                "Data": [
                    ["Nama Perusahaan", "Alamat Perusahaan", "Keterangan"],
                    ["PT Simulasi Satu", "Jl. Sudirman No. 1", "Aktif"],
                    ["CV Simulasi Dua", "Jl. Thamrin No. 2", "Aktif"],
                ]
            }
        )
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        result = detect_excel_headers(tmp_path)
        self.assertEqual(result.detected_header_row, 1)
        self.assertEqual(result.data_start_row, 2)
        self.assertEqual(list(result.headers), ["Nama Perusahaan", "Alamat Perusahaan", "Keterangan"])

    def test_header_detection_row_10_synthetic_jakon_bnba(self) -> None:
        content = self._create_jakon_like_workbook()
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        result = detect_excel_headers(tmp_path, sheet_name="GTK")
        self.assertEqual(result.selected_sheet, "GTK")
        self.assertEqual(result.detected_header_row, 10)
        self.assertEqual(result.data_start_row, 11)
        self.assertIn("Nama BNBA", result.headers)
        self.assertIn("Alamat", result.headers)
        self.assertEqual(result.total_data_rows, 3)

        engine = MappingEngine(field_definitions=RECIPIENT_FIELD_DEFINITIONS)
        recs = engine.map_headers(result.headers)
        mapped = {r.original_name: r.recommended_field for r in recs if r.recommended_field}
        self.assertEqual(mapped.get("Nama BNBA"), "nama_instansi")
        self.assertEqual(mapped.get("Alamat"), "alamat")

    def test_synonym_mapping_various_headers(self) -> None:
        engine = MappingEngine(field_definitions=RECIPIENT_FIELD_DEFINITIONS)
        recs = engine.map_headers(["Nama Pemberi Kerja", "Lokasi Perusahaan"])
        self.assertEqual(recs[0].recommended_field, "nama_instansi")
        self.assertEqual(recs[1].recommended_field, "alamat")
        self.assertEqual(get_confidence_category(100)[0], "high")
        self.assertEqual(get_confidence_category(80)[0], "medium")
        self.assertEqual(get_confidence_category(60)[0], "low")
        self.assertEqual(get_confidence_category(30)[0], "very_low")

    def test_unrecognizable_header_sheet_flags_low_confidence(self) -> None:
        content = _build_xlsx_bytes(
            {
                "Kosong": [
                    ["12345", "67890"],
                    ["11111", "22222"],
                ]
            }
        )
        with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        result = detect_excel_headers(tmp_path)
        self.assertIsNone(result.detected_header_row)

    def test_source_select_upload_excel_multi_sheet_and_manual_override(self) -> None:
        content = self._create_jakon_like_workbook()
        uploaded = SimpleUploadedFile(
            "Jakon_BNBA1_simulasi.xlsx",
            content,
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
        resp = self.client.post(reverse("excel_processing:index"), {"file": uploaded})
        self.assertEqual(resp.status_code, 302)
        upload = ExcelUpload.objects.get(uploaded_by=self.user)
        gtk_sheet = upload.sheets.get(sheet_name="GTK")

        # Mapping page uses real ExcelUpload & GTK sheet
        mapping_url = f"{reverse('data_mapping:excel_mapping', kwargs={'upload_id': upload.pk})}?sheet={gtk_sheet.pk}"
        page = self.client.get(mapping_url)
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Nama BNBA")
        self.assertContains(page, "Alamat")

        # Save mapping & continue to preview
        save_resp = self.client.post(
            mapping_url,
            {
                "action": "save_and_continue",
                "mapping_0": "",
                "mapping_1": "",
                "mapping_2": "nama_instansi",
                "mapping_3": "alamat",
                "mapping_4": "",
            },
        )
        self.assertEqual(save_resp.status_code, 302)

        # Preview page renders actual rows with preserved Excel row numbers
        preview_url = f"{reverse('data_mapping:excel_preview', kwargs={'upload_id': upload.pk})}?sheet={gtk_sheet.pk}"
        preview_resp = self.client.get(preview_url)
        self.assertEqual(preview_resp.status_code, 200)
        self.assertContains(preview_resp, "SMKS SANTO PAULUS")
        self.assertContains(preview_resp, "Baris 11")

        batch = PreparedBatch.objects.get(created_by=self.user, source_type=PreparedBatch.SourceType.EXCEL)
        self.assertEqual(batch.excel_upload, upload)
        self.assertEqual(batch.excel_sheet, gtk_sheet)

        # Confirm validation & unified preparation
        val_resp = self.client.post(
            reverse("data_mapping:validation_results"),
            {"batch": str(batch.pk), "action": "confirm_prepare"},
        )
        self.assertEqual(val_resp.status_code, 302)

        summary_resp = self.client.get(reverse("data_mapping:prepared_summary"))
        self.assertEqual(summary_resp.status_code, 200)
        self.assertContains(summary_resp, "SMKS SANTO PAULUS")

        # Document Templates & Document Generation receive prepared data
        tpl_resp = self.client.get(reverse("document_templates:index"))
        self.assertContains(tpl_resp, "Data Penerima Surat Siap Digunakan")
        gen_resp = self.client.get(reverse("document_generation:index"))
        self.assertContains(gen_resp, "Data Penerima Surat Siap Digunakan")

    def test_excel_validation_empty_required_and_duplicates(self) -> None:
        records = [
            {"row_number": 11, "nama_instansi": "PT Valid Satu", "alamat": "Jl. Merdeka 1"},
            {"row_number": 12, "nama_instansi": "   ", "alamat": "Jl. Merdeka 2"},
            {"row_number": 13, "nama_instansi": "PT Valid Satu", "alamat": "Jl. Merdeka 1"},
        ]
        report = validate_recipient_records(records)
        from apps.data_mapping.services import count_validation_breakdown

        breakdown = count_validation_breakdown(report)
        self.assertEqual(breakdown["total_records"], 3)
        self.assertEqual(breakdown["invalid_records"], 1)
        self.assertEqual(breakdown["warning_records"], 2)
        self.assertEqual(report.records[1].row_number, 12)

        dataset = prepare_unified_dataset(
            report=report,
            source_type="excel",
            source_file_name="simulasi.xlsx",
            sheet_name="GTK",
            selected_row_numbers=[11],
            allow_confirmed_duplicates=True,
        )
        self.assertEqual(
            list(dataset.records),
            [{"nama_instansi": "PT Valid Satu", "alamat": "Jl. Merdeka 1"}],
        )
        self.assertEqual(dataset.source_type, "excel")

    def test_manual_entry_1_row_5_rows_empty_rejection_and_inline_fix(self) -> None:
        # Default GET renders 1 company card and empty preview
        init_resp = self.client.get(reverse("data_mapping:manual_entry"))
        self.assertEqual(init_resp.status_code, 200)
        self.assertContains(init_resp, "Data Perusahaan #1")
        self.assertContains(init_resp, "Belum ada data perusahaan")

        # Empty field rejected by Django FormSet
        bad_resp = self.client.post(
            reverse("data_mapping:manual_entry"),
            {
                "action": "save",
                "companies-TOTAL_FORMS": "1",
                "companies-INITIAL_FORMS": "0",
                "companies-MIN_NUM_FORMS": "1",
                "companies-MAX_NUM_FORMS": "1000",
                "companies-0-nama_instansi": "PT Maju Bersama",
                "companies-0-alamat": "   ",
            },
        )
        self.assertEqual(bad_resp.status_code, 200)
        self.assertContains(bad_resp, "Validasi Formulir Gagal")

        # 5 companies submitted -> saved to DB PreparedBatch -> validated -> unified schema
        post_data = {
            "action": "save_and_validate",
            "companies-TOTAL_FORMS": "5",
            "companies-INITIAL_FORMS": "0",
            "companies-MIN_NUM_FORMS": "1",
            "companies-MAX_NUM_FORMS": "1000",
        }
        for i in range(5):
            post_data[f"companies-{i}-nama_instansi"] = f"PT Uji {i + 1}"
            post_data[f"companies-{i}-alamat"] = f"Jl. Contoh No. {i + 1}"

        five_resp = self.client.post(reverse("data_mapping:manual_entry"), post_data)
        self.assertEqual(five_resp.status_code, 302)

        batch = PreparedBatch.objects.get(created_by=self.user, source_type=PreparedBatch.SourceType.MANUAL)
        self.assertEqual(batch.total_records, 5)
        self.assertEqual(batch.valid_records, 5)

        # Inline edit on item #1 in validation_results
        first_item = PreparedRecipientItem.objects.filter(batch=batch).order_by("row_number").first()
        edit_resp = self.client.post(
            reverse("data_mapping:validation_results"),
            {
                "batch": str(batch.pk),
                "action": "edit_item",
                "item_id": str(first_item.pk),
                "nama_instansi": "PT Uji Satu Diperbaiki",
                "alamat": "Jl. Contoh Baru No. 1",
            },
        )
        self.assertEqual(edit_resp.status_code, 302)

        prep_resp = self.client.post(
            reverse("data_mapping:validation_results"),
            {"batch": str(batch.pk), "action": "confirm_prepare"},
        )
        self.assertEqual(prep_resp.status_code, 302)

        session_payload = get_prepared_data_for_generation(self.client)
        self.assertIsNotNone(session_payload)
        self.assertEqual(session_payload["metadata"]["source_type"], "manual")
        self.assertEqual(session_payload["metadata"]["total_records"], 5)
        self.assertEqual(
            session_payload["records"][0],
            {"nama_instansi": "PT Uji Satu Diperbaiki", "alamat": "Jl. Contoh Baru No. 1"},
        )
