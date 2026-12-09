from __future__ import annotations

import json
from typing import Any, Sequence

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render

from apps.data_mapping.models import MappingConfiguration
from apps.data_mapping.services import (
    RECIPIENT_FIELD_DEFINITIONS,
    ExcelSheetPreview,
    MappingEngine,
    count_validation_breakdown,
    detect_excel_headers,
    get_prepared_data_for_generation,
    get_simulated_excel_data,
    prepare_unified_dataset,
    save_prepared_dataset_to_session,
    validate_recipient_records,
)
from apps.data_mapping.services.data_preparation import DataPreparationError
from apps.data_mapping.services.excel_adapter import (
    ExcelUploadError,
    extract_mapped_rows_from_excel,
    resolve_stored_excel_path,
    save_and_inspect_uploaded_excel,
)
from apps.data_mapping.services.mapping_persistence import (
    MappingValidationError,
    build_mapping_context,
    reset_mapping_configuration,
    save_mapping_configuration,
)

EXCEL_SESSION_KEY = "bdoc_excel_session"
MANUAL_SESSION_KEY = "bdoc_manual_entries"


def _get_active_excel_session(request: HttpRequest) -> dict[str, Any] | None:
    session_data = request.session.get(EXCEL_SESSION_KEY)
    if not isinstance(session_data, dict):
        return None
    if not session_data.get("stored_token") or not session_data.get("sheet_name"):
        return None
    return session_data


def _build_uploaded_preview_and_detection(
    excel_session: dict[str, Any],
) -> tuple[ExcelSheetPreview, Any]:
    file_path = resolve_stored_excel_path(str(excel_session["stored_token"]))
    override_row = excel_session.get("header_row")
    override_int = int(override_row) if override_row else None
    detection = detect_excel_headers(
        file_path,
        sheet_name=str(excel_session["sheet_name"]),
        override_header_row=override_int,
        field_definitions=RECIPIENT_FIELD_DEFINITIONS,
    )
    sample_rows = _read_sample_rows_for_preview(
        file_path=file_path,
        sheet_name=detection.selected_sheet,
        header_row=detection.detected_header_row or 1,
        headers=detection.headers,
    )
    preview = ExcelSheetPreview(
        source_reference=f"upload:{excel_session['stored_token']}",
        file_name=str(excel_session.get("file_name") or file_path.name),
        sheet_name=detection.selected_sheet,
        headers=detection.headers,
        sample_rows=sample_rows,
        is_mock=False,
    )
    return preview, detection


def _read_sample_rows_for_preview(
    *,
    file_path: Any,
    sheet_name: str,
    header_row: int,
    headers: Sequence[str],
    limit: int = 5,
) -> tuple[dict[str, str], ...]:
    from openpyxl import load_workbook

    wb = load_workbook(filename=file_path, read_only=True, data_only=True)
    try:
        ws = wb[sheet_name]
        rows: list[dict[str, str]] = []
        for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
            if not any(v is not None and str(v).strip() != "" for v in row):
                continue
            record = {
                header: (str(row[i]).strip() if i < len(row) and row[i] is not None else "")
                for i, header in enumerate(headers)
            }
            rows.append(record)
            if len(rows) >= limit:
                break
        return tuple(rows)
    finally:
        wb.close()


def _get_saved_mapping_dict(preview: ExcelSheetPreview) -> dict[str, str]:
    config = (
        MappingConfiguration.objects.filter(
            source_reference=preview.source_reference,
            sheet_name=preview.sheet_name,
        )
        .prefetch_related("items")
        .first()
    )
    if config is None:
        return {}
    return {
        item.excel_header: item.target_field
        for item in config.items.all()
        if item.target_field
    }


def _build_excel_validation_bundle(
    excel_session: dict[str, Any],
) -> dict[str, Any]:
    preview, detection = _build_uploaded_preview_and_detection(excel_session)
    mapping_dict = _get_saved_mapping_dict(preview)
    if "nama_instansi" not in mapping_dict.values() or "alamat" not in mapping_dict.values():
        raise ValueError(
            "Kolom wajib 'nama_instansi' dan 'alamat' belum dipetakan dan disimpan."
        )

    file_path = resolve_stored_excel_path(str(excel_session["stored_token"]))
    extracted_rows = extract_mapped_rows_from_excel(
        file_path=file_path,
        sheet_name=detection.selected_sheet,
        header_row=detection.detected_header_row or 1,
        headers=detection.headers,
        mapping_dict=mapping_dict,
    )
    report = validate_recipient_records(extracted_rows)
    breakdown = count_validation_breakdown(report)

    record_by_row = {
        int(row.get("row_number", 0)): row for row in extracted_rows
    }
    enriched_results = []
    for result in report.records:
        source_rec = record_by_row.get(result.row_number, {})
        hard_errors = [e for e in result.errors if e.error_code != "POSSIBLE_DUPLICATE_RECIPIENT"]
        dup_warnings = [e for e in result.errors if e.error_code == "POSSIBLE_DUPLICATE_RECIPIENT"]
        enriched_results.append(
            {
                "row_number": result.row_number,
                "nama_instansi": source_rec.get("nama_instansi", ""),
                "alamat": source_rec.get("alamat", ""),
                "status": result.status,
                "has_errors": bool(hard_errors),
                "has_warnings": bool(dup_warnings),
                "errors": hard_errors,
                "warnings": dup_warnings,
                "normalized_data": result.normalized_data,
            }
        )

    return {
        "source_type": "excel",
        "source_file_name": preview.file_name,
        "sheet_name": detection.selected_sheet,
        "header_row": detection.detected_header_row,
        "data_start_row": detection.data_start_row,
        "report": report,
        "breakdown": breakdown,
        "rows": enriched_results,
    }


def _build_manual_validation_bundle(
    manual_entries: list[dict[str, Any]],
) -> dict[str, Any]:
    records = [
        {
            "row_number": idx,
            "nama_instansi": str(item.get("nama_instansi", "")),
            "alamat": str(item.get("alamat", "")),
        }
        for idx, item in enumerate(manual_entries, start=1)
    ]
    report = validate_recipient_records(records)
    breakdown = count_validation_breakdown(report)

    record_by_row = {int(rec["row_number"]): rec for rec in records}
    enriched_results = []
    for result in report.records:
        source_rec = record_by_row.get(result.row_number, {})
        hard_errors = [e for e in result.errors if e.error_code != "POSSIBLE_DUPLICATE_RECIPIENT"]
        dup_warnings = [e for e in result.errors if e.error_code == "POSSIBLE_DUPLICATE_RECIPIENT"]
        enriched_results.append(
            {
                "row_number": result.row_number,
                "nama_instansi": source_rec.get("nama_instansi", ""),
                "alamat": source_rec.get("alamat", ""),
                "status": result.status,
                "has_errors": bool(hard_errors),
                "has_warnings": bool(dup_warnings),
                "errors": hard_errors,
                "warnings": dup_warnings,
                "normalized_data": result.normalized_data,
            }
        )

    return {
        "source_type": "manual",
        "source_file_name": None,
        "sheet_name": None,
        "header_row": None,
        "data_start_row": None,
        "report": report,
        "breakdown": breakdown,
        "rows": enriched_results,
    }


@login_required
def source_select(request: HttpRequest) -> HttpResponse:
    """Halaman Pemilihan Sumber Data (Dual Data Input): Upload Excel atau Input Manual."""
    active_excel = _get_active_excel_session(request)
    manual_entries = request.session.get(MANUAL_SESSION_KEY, [])
    upload_error: str | None = None

    if request.method == "POST":
        action = request.POST.get("action", "upload_excel").strip()
        if action == "clear_excel":
            request.session.pop(EXCEL_SESSION_KEY, None)
            request.session.modified = True
            messages.info(request, "Sesi file Excel telah dibersihkan.")
            return redirect("data_mapping:source_select")

        uploaded_file = request.FILES.get("excel_file")
        if uploaded_file is None:
            upload_error = "Pilih file Excel (.xlsx) terlebih dahulu sebelum melanjutkan."
        else:
            try:
                ctx = save_and_inspect_uploaded_excel(uploaded_file)
            except ExcelUploadError as exc:
                upload_error = str(exc)
            else:
                request.session[EXCEL_SESSION_KEY] = {
                    "stored_token": ctx.stored_token,
                    "file_name": ctx.original_file_name,
                    "sheet_name": ctx.detection.selected_sheet,
                    "header_row": ctx.detection.detected_header_row,
                    "available_sheets": list(ctx.detection.sheet_names),
                }
                request.session.modified = True
                messages.success(
                    request,
                    f"File '{ctx.original_file_name}' berhasil diunggah. "
                    f"Worksheet '{ctx.detection.selected_sheet}' terdeteksi dengan header pada baris {ctx.detection.detected_header_row}.",
                )
                return redirect("data_mapping:index")

    return render(
        request,
        "data_mapping/source_select.html",
        {
            "page_title": "Siapkan Data Penerima Surat",
            "active_excel": active_excel,
            "manual_count": len(manual_entries) if isinstance(manual_entries, list) else 0,
            "upload_error": upload_error,
        },
    )


@login_required
def index(request: HttpRequest) -> HttpResponse:
    """Halaman Pemetaan Kolom Excel untuk meninjau, mengubah, dan menyimpan mapping."""
    excel_session = _get_active_excel_session(request)
    detection = None
    validation_error: str | None = None

    if excel_session is not None:
        try:
            preview, detection = _build_uploaded_preview_and_detection(excel_session)
            engine = MappingEngine(field_definitions=RECIPIENT_FIELD_DEFINITIONS)
        except Exception as exc:
            messages.error(
                request,
                f"File Excel pada sesi tidak dapat dibaca ({exc}). Silakan unggah ulang.",
            )
            request.session.pop(EXCEL_SESSION_KEY, None)
            request.session.modified = True
            return redirect("data_mapping:source_select")
    else:
        preview = get_simulated_excel_data()
        engine = MappingEngine()

    if request.method == "POST":
        action = request.POST.get("action", "").strip()

        if action == "change_sheet" and excel_session is not None:
            selected_sheet = request.POST.get("selected_sheet", "").strip()
            selected_header_raw = request.POST.get("selected_header_row", "").strip()
            if selected_sheet in (detection.sheet_names if detection else ()):
                excel_session["sheet_name"] = selected_sheet
                if selected_header_raw.isdigit() and int(selected_header_raw) >= 1:
                    excel_session["header_row"] = int(selected_header_raw)
                else:
                    excel_session["header_row"] = None
                request.session[EXCEL_SESSION_KEY] = excel_session
                request.session.modified = True
                messages.info(
                    request,
                    f"Worksheet diubah ke '{selected_sheet}'.",
                )
            else:
                messages.warning(request, "Worksheet yang dipilih tidak ditemukan.")
            return redirect("data_mapping:index")

        if action == "recommend":
            reset_mapping_configuration(
                preview=preview,
                user=request.user,
                request=request,
            )
            messages.info(
                request,
                "Rekomendasi pemetaan otomatis telah dijalankan ulang oleh mesin mapping.",
            )
            return redirect("data_mapping:index")

        if action == "reset":
            reset_mapping_configuration(
                preview=preview,
                user=request.user,
                request=request,
            )
            messages.info(
                request,
                "Pemetaan dikembalikan ke kondisi rekomendasi awal.",
            )
            return redirect("data_mapping:index")

        if action == "save":
            submitted_mappings = {
                idx: request.POST.get(f"mapping_{idx}", "")
                for idx in range(len(preview.headers))
            }
            try:
                _, unmapped_required = save_mapping_configuration(
                    preview=preview,
                    submitted_mappings=submitted_mappings,
                    user=request.user,
                    request=request,
                    engine=engine,
                )
            except MappingValidationError as exc:
                validation_error = str(exc)
            else:
                if unmapped_required:
                    missing_labels = ", ".join(field.label for field in unmapped_required)
                    messages.warning(
                        request,
                        f"Pemetaan disimpan sementara, namun field wajib berikut belum dipetakan: {missing_labels}.",
                    )
                else:
                    messages.success(
                        request,
                        "Konfigurasi pemetaan kolom berhasil disimpan dan terkonfirmasi.",
                    )
                return redirect("data_mapping:index")
        else:
            validation_error = "Aksi pemetaan tidak dikenali."

    context = build_mapping_context(preview, engine=engine)
    context.update(
        {
            "page_title": "Pemetaan Kolom Excel",
            "validation_error": validation_error,
            "excel_session": excel_session,
            "detection": detection,
            "is_uploaded_excel": excel_session is not None,
        }
    )
    return render(request, "data_mapping/index.html", context)


@login_required
def manual_entry(request: HttpRequest) -> HttpResponse:
    """Halaman Input Data Perusahaan / Instansi secara manual (1 atau beberapa data)."""
    saved_entries = request.session.get(MANUAL_SESSION_KEY, [])
    if not isinstance(saved_entries, list):
        saved_entries = []

    form_error: str | None = None
    draft_entries = list(saved_entries) if saved_entries else [{"nama_instansi": "", "alamat": ""}]

    if request.method == "POST":
        action = request.POST.get("action", "save").strip()
        if action == "reset":
            request.session.pop(MANUAL_SESSION_KEY, None)
            request.session.modified = True
            messages.info(request, "Formulir input data manual telah direset.")
            return redirect("data_mapping:manual_entry")

        names = request.POST.getlist("nama_instansi")
        addresses = request.POST.getlist("alamat")
        row_count = max(len(names), len(addresses))
        parsed_entries: list[dict[str, str]] = []
        invalid_rows: list[int] = []

        for idx in range(row_count):
            name_val = names[idx].strip() if idx < len(names) else ""
            addr_val = addresses[idx].strip() if idx < len(addresses) else ""
            parsed_entries.append({"nama_instansi": name_val, "alamat": addr_val})
            if not name_val or not addr_val:
                invalid_rows.append(idx + 1)

        if not parsed_entries:
            form_error = "Minimal satu data perusahaan/instansi harus diisi."
            draft_entries = [{"nama_instansi": "", "alamat": ""}]
        elif invalid_rows:
            row_list = ", ".join(str(r) for r in invalid_rows)
            form_error = (
                f"Nama Perusahaan/Instansi dan Alamat wajib diisi pada baris ke-{row_list}."
            )
            draft_entries = parsed_entries
        else:
            request.session[MANUAL_SESSION_KEY] = parsed_entries
            request.session.modified = True
            messages.success(
                request,
                f"{len(parsed_entries)} data perusahaan/instansi berhasil disimpan ke sesi kerja.",
            )
            if action == "save_and_validate":
                return redirect("/mapping/validasi/?source=manual")
            return redirect("data_mapping:manual_entry")

    return render(
        request,
        "data_mapping/manual_entry.html",
        {
            "page_title": "Input Data Perusahaan / Instansi",
            "entries": draft_entries,
            "entries_json": json.dumps(draft_entries),
            "saved_count": len(saved_entries),
            "form_error": form_error,
        },
    )


@login_required
def excel_preview(request: HttpRequest) -> HttpResponse:
    """Halaman Preview Data Excel dengan pagination, pencarian, dan filter valid/tidak valid."""
    excel_session = _get_active_excel_session(request)
    if excel_session is None:
        messages.warning(
            request,
            "Belum ada file Excel yang diunggah. Silakan pilih sumber data terlebih dahulu.",
        )
        return redirect("data_mapping:source_select")

    try:
        bundle = _build_excel_validation_bundle(excel_session)
    except ValueError as exc:
        messages.warning(request, str(exc))
        return redirect("data_mapping:index")
    except Exception as exc:
        messages.error(request, f"Gagal membaca data Excel: {exc}")
        return redirect("data_mapping:index")

    search_query = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "all").strip().lower()

    rows = bundle["rows"]
    if status_filter == "valid":
        rows = [r for r in rows if not r["has_errors"]]
    elif status_filter == "invalid":
        rows = [r for r in rows if r["has_errors"]]
    elif status_filter == "warning":
        rows = [r for r in rows if r["has_warnings"]]

    if search_query:
        q_lower = search_query.lower()
        rows = [
            r
            for r in rows
            if q_lower in str(r["nama_instansi"]).lower()
            or q_lower in str(r["alamat"]).lower()
            or q_lower in str(r["row_number"])
        ]

    paginator = Paginator(rows, 25)
    page_number = request.GET.get("page", 1)
    page_obj = paginator.get_page(page_number)

    return render(
        request,
        "data_mapping/excel_preview.html",
        {
            "page_title": "Preview Data Excel",
            "bundle": bundle,
            "page_obj": page_obj,
            "total_all": bundle["breakdown"]["total_records"],
            "total_filtered": paginator.count,
            "search_query": search_query,
            "status_filter": status_filter,
        },
    )


@login_required
def validation_results(request: HttpRequest) -> HttpResponse:
    """Halaman Hasil Validasi Data untuk sumber Excel maupun Input Manual."""
    requested_source = request.GET.get("source") or request.POST.get("source")
    excel_session = _get_active_excel_session(request)
    manual_entries = request.session.get(MANUAL_SESSION_KEY, [])

    if requested_source == "manual":
        source_type = "manual"
    elif requested_source == "excel":
        source_type = "excel"
    elif excel_session is not None:
        source_type = "excel"
    elif manual_entries:
        source_type = "manual"
    else:
        messages.warning(
            request,
            "Belum ada data Excel atau input manual yang siap divalidasi.",
        )
        return redirect("data_mapping:source_select")

    if source_type == "excel":
        if excel_session is None:
            messages.warning(request, "Sesi file Excel tidak ditemukan.")
            return redirect("data_mapping:source_select")
        try:
            bundle = _build_excel_validation_bundle(excel_session)
        except ValueError as exc:
            messages.warning(request, str(exc))
            return redirect("data_mapping:index")
        except Exception as exc:
            messages.error(request, f"Gagal memvalidasi data Excel: {exc}")
            return redirect("data_mapping:index")
    else:
        if not isinstance(manual_entries, list) or not manual_entries:
            messages.warning(
                request,
                "Belum ada data input manual yang tersimpan. Silakan isi formulir terlebih dahulu.",
            )
            return redirect("data_mapping:manual_entry")
        bundle = _build_manual_validation_bundle(manual_entries)

    preparation_error: str | None = None
    if request.method == "POST":
        selected_raw = request.POST.getlist("selected_rows")
        selected_rows: list[int] | None = None
        if selected_raw:
            selected_rows = [int(val) for val in selected_raw if val.isdigit()]
        allow_duplicates = request.POST.get("allow_confirmed_duplicates") == "on"

        try:
            dataset = prepare_unified_dataset(
                report=bundle["report"],
                source_type=source_type,
                source_file_name=bundle["source_file_name"],
                sheet_name=bundle["sheet_name"],
                selected_row_numbers=selected_rows,
                allow_confirmed_duplicates=allow_duplicates,
            )
        except DataPreparationError as exc:
            preparation_error = str(exc)
        else:
            save_prepared_dataset_to_session(request, dataset)
            messages.success(
                request,
                f"{dataset.total_records} data penerima surat valid berhasil disiapkan untuk Generate Dokumen.",
            )
            return redirect("data_mapping:prepared_summary")

    issue_filter = request.GET.get("filter", "all").strip().lower()
    rows = bundle["rows"]
    if issue_filter == "issues":
        rows = [r for r in rows if r["has_errors"] or r["has_warnings"]]
    elif issue_filter == "invalid":
        rows = [r for r in rows if r["has_errors"]]
    elif issue_filter == "valid":
        rows = [r for r in rows if not r["has_errors"]]

    paginator = Paginator(rows, 25)
    page_obj = paginator.get_page(request.GET.get("page", 1))

    return render(
        request,
        "data_mapping/validation_results.html",
        {
            "page_title": "Hasil Validasi Data",
            "bundle": bundle,
            "source_type": source_type,
            "page_obj": page_obj,
            "issue_filter": issue_filter,
            "preparation_error": preparation_error,
        },
    )


@login_required
def prepared_summary(request: HttpRequest) -> HttpResponse:
    """Halaman ringkasan Unified Data Preparation yang siap diteruskan ke Generate Dokumen."""
    prepared_payload = get_prepared_data_for_generation(request)
    if prepared_payload is None:
        messages.info(
            request,
            "Belum ada data final yang disiapkan. Silakan pilih sumber data dan selesaikan validasi terlebih dahulu.",
        )
        return redirect("data_mapping:source_select")

    records = prepared_payload.get("records", [])
    paginator = Paginator(records, 25)
    page_obj = paginator.get_page(request.GET.get("page", 1))

    return render(
        request,
        "data_mapping/prepared_summary.html",
        {
            "page_title": "Data Siap untuk Generate Dokumen",
            "metadata": prepared_payload.get("metadata", {}),
            "records_sample_json": json.dumps(
                records[:5], indent=2, ensure_ascii=False
            ),
            "page_obj": page_obj,
            "total_records": len(records),
        },
    )
