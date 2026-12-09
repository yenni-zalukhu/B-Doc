from __future__ import annotations

import json
from typing import Any

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from apps.data_mapping.forms import ManualRecipientFormSet
from apps.data_mapping.models import (
    MappingConfiguration,
    PreparedBatch,
    PreparedRecipientItem,
)
from apps.data_mapping.services import (
    RECIPIENT_FIELD_DEFINITIONS,
    DataPreparationError,
    ExcelIntegrationError,
    MappingEngine,
    build_excel_preview_from_upload,
    confirm_prepared_batch_for_generation,
    extract_mapped_rows_from_sheet,
    get_active_prepared_batch,
    get_authorized_excel_upload,
    get_prepared_data_for_generation,
    revalidate_prepared_batch,
    save_prepared_batch_to_db,
    save_prepared_dataset_to_session,
    set_active_prepared_batch,
)
from apps.data_mapping.services.mapping_persistence import (
    MappingValidationError,
    build_mapping_context,
    reset_mapping_configuration,
    save_mapping_configuration,
)
from apps.excel_processing.services import get_ready_uploads_for_mapping


def _get_saved_mapping_config(
    *,
    upload_id: int,
    sheet_name: str,
) -> MappingConfiguration | None:
    return (
        MappingConfiguration.objects.filter(
            source_reference=f"excel_upload:{upload_id}",
            sheet_name=sheet_name,
        )
        .prefetch_related("items")
        .first()
    )


@login_required
def source_select(request: HttpRequest) -> HttpResponse:
    """Halaman pemilihan metode penyediaan data (tanpa duplikasi form upload atau manual)."""
    return render(
        request,
        "data_mapping/source_select.html",
        {
            "page_title": "Pilih Metode Penyediaan Data",
        },
    )


@login_required
def index(request: HttpRequest) -> HttpResponse:
    """Entry point pemetaan kolom: mengarahkan ke upload aktual atau menampilkan empty state."""
    upload_param = request.GET.get("upload", "").strip()
    if upload_param.isdigit():
        return redirect("data_mapping:excel_mapping", upload_id=int(upload_param))

    ready_uploads = list(get_ready_uploads_for_mapping(request.user)[:5])
    return render(
        request,
        "data_mapping/index.html",
        {
            "page_title": "Pemetaan Kolom Excel",
            "has_upload": False,
            "ready_uploads": ready_uploads,
        },
    )


@login_required
def excel_mapping(request: HttpRequest, upload_id: int) -> HttpResponse:
    """Step 3 Workflow Excel: Automatic & Manual Column Mapping untuk ExcelUpload aktual."""
    sheet_param = request.GET.get("sheet", "").strip()
    sheet_id = int(sheet_param) if sheet_param.isdigit() else None

    try:
        upload, sheet = get_authorized_excel_upload(
            request.user,
            upload_id,
            sheet_id=sheet_id,
        )
    except ExcelIntegrationError as exc:
        messages.warning(request, str(exc))
        return redirect("excel_processing:index")

    preview = build_excel_preview_from_upload(upload, sheet)
    engine = MappingEngine(field_definitions=RECIPIENT_FIELD_DEFINITIONS)
    validation_error: str | None = None

    if request.method == "POST":
        action = request.POST.get("action", "").strip()
        redirect_url = f"{reverse('data_mapping:excel_mapping', kwargs={'upload_id': upload.pk})}?sheet={sheet.pk}"

        if action in {"recommend", "reset"}:
            reset_mapping_configuration(
                preview=preview,
                user=request.user,
                request=request,
            )
            msg = (
                "Rekomendasi pemetaan otomatis telah dijalankan ulang."
                if action == "recommend"
                else "Pemetaan dikembalikan ke rekomendasi awal."
            )
            messages.info(request, msg)
            return redirect(redirect_url)

        if action in {"save", "save_and_continue"}:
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
                    return redirect(redirect_url)

                messages.success(
                    request,
                    "Konfigurasi pemetaan kolom berhasil disimpan dan terkonfirmasi.",
                )
                if action == "save_and_continue":
                    preview_url = reverse(
                        "data_mapping:excel_preview",
                        kwargs={"upload_id": upload.pk},
                    )
                    return redirect(f"{preview_url}?sheet={sheet.pk}")
                return redirect(redirect_url)
        else:
            validation_error = "Aksi pemetaan tidak dikenali."

    context = build_mapping_context(preview, engine=engine)
    sheets = list(upload.sheets.order_by("sheet_index"))
    context.update(
        {
            "page_title": f"Pemetaan Kolom — {upload.original_filename}",
            "has_upload": True,
            "upload": upload,
            "active_sheet": sheet,
            "sheets": sheets,
            "validation_error": validation_error,
        }
    )
    return render(request, "data_mapping/index.html", context)


@login_required
def excel_preview(request: HttpRequest, upload_id: int) -> HttpResponse:
    """Step 4 Workflow Excel: Review & Preview Data Excel aktual dengan pagination & filter."""
    sheet_param = request.GET.get("sheet", "").strip()
    sheet_id = int(sheet_param) if sheet_param.isdigit() else None

    try:
        upload, sheet = get_authorized_excel_upload(
            request.user,
            upload_id,
            sheet_id=sheet_id,
        )
    except ExcelIntegrationError as exc:
        messages.warning(request, str(exc))
        return redirect("excel_processing:index")

    config = _get_saved_mapping_config(upload_id=upload.pk, sheet_name=sheet.sheet_name)
    mapping_dict: dict[str, str] = {}
    if config is not None:
        mapping_dict = {
            item.excel_header: item.target_field
            for item in config.items.all()
            if item.target_field
        }

    if (
        config is None
        or not config.is_confirmed
        or "nama_instansi" not in mapping_dict.values()
        or "alamat" not in mapping_dict.values()
    ):
        messages.warning(
            request,
            "Silakan lengkapi dan simpan pemetaan field wajib (Nama Perusahaan/Instansi dan Alamat) terlebih dahulu.",
        )
        mapping_url = reverse("data_mapping:excel_mapping", kwargs={"upload_id": upload.pk})
        return redirect(f"{mapping_url}?sheet={sheet.pk}")

    extracted_rows = extract_mapped_rows_from_sheet(
        sheet=sheet,
        mapping_dict=mapping_dict,
    )
    existing_batch = PreparedBatch.objects.filter(
        created_by=request.user,
        source_type=PreparedBatch.SourceType.EXCEL,
        excel_upload=upload,
        excel_sheet=sheet,
    ).first()

    batch, _, breakdown = save_prepared_batch_to_db(
        user=request.user,
        source_type=PreparedBatch.SourceType.EXCEL,
        records=extracted_rows,
        excel_upload=upload,
        excel_sheet=sheet,
        mapping_configuration=config,
        source_name=upload.original_filename,
        sheet_name=sheet.sheet_name,
        existing_batch=existing_batch,
    )
    set_active_prepared_batch(request, batch)

    search_query = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "all").strip().lower()

    items_qs = batch.items.order_by("row_number")
    if status_filter == "valid":
        items_qs = items_qs.filter(is_valid=True)
    elif status_filter == "invalid":
        items_qs = items_qs.filter(is_valid=False)
    elif status_filter == "warning":
        items_qs = items_qs.filter(has_duplicate_warning=True)

    rows_list = list(items_qs)
    if search_query:
        q_lower = search_query.lower()
        rows_list = [
            item
            for item in rows_list
            if q_lower in item.nama_instansi.lower()
            or q_lower in item.alamat.lower()
            or q_lower in str(item.row_number)
        ]

    paginator = Paginator(rows_list, 25)
    page_obj = paginator.get_page(request.GET.get("page", 1))

    field_labels = {f.key: f.label for f in RECIPIENT_FIELD_DEFINITIONS}
    mapped_fields_summary = [
        {"excel_col": col, "target_label": field_labels.get(target, target)}
        for col, target in mapping_dict.items()
    ]
    unmapped_columns = [
        col for col in sheet.column_names if col not in mapping_dict
    ]

    return render(
        request,
        "data_mapping/excel_preview.html",
        {
            "page_title": f"Review & Preview Data — {upload.original_filename}",
            "upload": upload,
            "active_sheet": sheet,
            "batch": batch,
            "breakdown": breakdown,
            "page_obj": page_obj,
            "total_all": breakdown["total_records"],
            "total_filtered": paginator.count,
            "search_query": search_query,
            "status_filter": status_filter,
            "mapped_fields_summary": mapped_fields_summary,
            "unmapped_columns": unmapped_columns,
        },
    )


@login_required
def manual_entry(request: HttpRequest) -> HttpResponse:
    """Workflow Kedua: Input Manual dinamis menggunakan Django FormSet & persistensi DB."""
    existing_batch = PreparedBatch.objects.filter(
        created_by=request.user,
        source_type=PreparedBatch.SourceType.MANUAL,
    ).order_by("-updated_at").first()

    saved_items = (
        list(existing_batch.items.order_by("row_number"))
        if existing_batch is not None
        else []
    )
    form_error: str | None = None

    if request.method == "POST":
        action = request.POST.get("action", "save").strip()
        if action == "reset":
            if existing_batch is not None:
                existing_batch.delete()
            if request.session.get("bdoc_active_prepared_batch_id") == (
                existing_batch.pk if existing_batch else None
            ):
                request.session.pop("bdoc_active_prepared_batch_id", None)
                request.session.modified = True
            messages.info(request, "Formulir input data manual telah direset.")
            return redirect("data_mapping:manual_entry")

        formset = ManualRecipientFormSet(request.POST, prefix="companies")
        if formset.is_valid():
            records: list[dict[str, Any]] = []
            for form in formset:
                cleaned = getattr(form, "cleaned_data", None) or {}
                if not cleaned or cleaned.get("DELETE"):
                    continue
                records.append(
                    {
                        "row_number": len(records) + 1,
                        "nama_instansi": cleaned["nama_instansi"],
                        "alamat": cleaned["alamat"],
                    }
                )

            if not records:
                form_error = "Minimal satu perusahaan atau instansi harus diisi."
            else:
                batch, _, _ = save_prepared_batch_to_db(
                    user=request.user,
                    source_type=PreparedBatch.SourceType.MANUAL,
                    records=records,
                    source_name="Input Data Manual",
                    sheet_name="Manual",
                    existing_batch=existing_batch,
                )
                set_active_prepared_batch(request, batch)
                messages.success(
                    request,
                    f"{len(records)} data perusahaan/instansi berhasil disimpan ke database.",
                )
                if action == "save_and_validate":
                    return redirect(
                        f"{reverse('data_mapping:validation_results')}?batch={batch.pk}"
                    )
                return redirect("data_mapping:manual_entry")
        else:
            form_error = "Periksa kembali input perusahaan/instansi. Pastikan semua field wajib telah diisi."
    else:
        initial_data = (
            [
                {"nama_instansi": item.nama_instansi, "alamat": item.alamat}
                for item in saved_items
            ]
            if saved_items
            else [{"nama_instansi": "", "alamat": ""}]
        )
        formset = ManualRecipientFormSet(initial=initial_data, prefix="companies")

    preview_rows = [
        {
            "row_number": idx + 1,
            "nama_instansi": item.nama_instansi,
            "alamat": item.alamat,
            "is_valid": item.is_valid,
        }
        for idx, item in enumerate(saved_items)
    ]

    return render(
        request,
        "data_mapping/manual_entry.html",
        {
            "page_title": "Input Data Perusahaan / Instansi",
            "formset": formset,
            "form_error": form_error,
            "saved_batch": existing_batch,
            "preview_rows": preview_rows,
        },
    )


@login_required
def validation_results(request: HttpRequest) -> HttpResponse:
    """Step Validasi Data terpadu untuk sumber Upload Excel maupun Input Manual."""
    batch_param = (request.GET.get("batch") or request.POST.get("batch") or "").strip()
    source_param = (request.GET.get("source") or request.POST.get("source") or "").strip()

    batch: PreparedBatch | None = None
    if batch_param.isdigit():
        batch = PreparedBatch.objects.select_related(
            "excel_upload", "excel_sheet", "mapping_configuration"
        ).filter(pk=int(batch_param), created_by=request.user).first()
    elif source_param in {PreparedBatch.SourceType.EXCEL, PreparedBatch.SourceType.MANUAL}:
        batch = get_active_prepared_batch(request, source_type=source_param)
    else:
        batch = get_active_prepared_batch(request)

    if batch is None:
        return render(
            request,
            "data_mapping/validation_results.html",
            {
                "page_title": "Validasi Data Penerima Surat",
                "has_batch": False,
            },
        )

    set_active_prepared_batch(request, batch)
    preparation_error: str | None = None

    if request.method == "POST":
        action = request.POST.get("action", "confirm_prepare").strip()

        if action == "edit_item":
            item_id = request.POST.get("item_id", "").strip()
            if item_id.isdigit():
                item = get_object_or_404(PreparedRecipientItem, pk=int(item_id), batch=batch)
                item.nama_instansi = request.POST.get("nama_instansi", "").strip()[:255]
                item.alamat = request.POST.get("alamat", "").strip()
                item.save(update_fields=["nama_instansi", "alamat", "updated_at"])
                revalidate_prepared_batch(batch)
                messages.success(
                    request,
                    f"Data baris #{item.row_number} diperbarui dan divalidasi ulang.",
                )
            return redirect(f"{reverse('data_mapping:validation_results')}?batch={batch.pk}")

        if action == "delete_item":
            item_id = request.POST.get("item_id", "").strip()
            if item_id.isdigit():
                if batch.items.count() <= 1:
                    messages.warning(
                        request,
                        "Minimal satu baris data harus dipertahankan dalam batch.",
                    )
                else:
                    item = get_object_or_404(PreparedRecipientItem, pk=int(item_id), batch=batch)
                    row_num = item.row_number
                    item.delete()
                    revalidate_prepared_batch(batch)
                    messages.info(request, f"Baris #{row_num} dihapus dari batch validasi.")
            return redirect(f"{reverse('data_mapping:validation_results')}?batch={batch.pk}")

        selected_raw = request.POST.getlist("selected_rows")
        selected_rows: list[int] | None = (
            [int(val) for val in selected_raw if val.isdigit()] if selected_raw else None
        )
        allow_duplicates = request.POST.get("allow_confirmed_duplicates") == "on"

        try:
            dataset = confirm_prepared_batch_for_generation(
                batch=batch,
                selected_row_numbers=selected_rows,
                allow_confirmed_duplicates=allow_duplicates,
                user=request.user,
                request=request,
            )
        except DataPreparationError as exc:
            preparation_error = str(exc)
        else:
            save_prepared_dataset_to_session(request, dataset)
            messages.success(
                request,
                f"{dataset.total_records} data penerima surat valid berhasil disimpan dan siap untuk Generate Dokumen.",
            )
            return redirect("data_mapping:prepared_summary")

    issue_filter = request.GET.get("filter", "all").strip().lower()
    items_qs = batch.items.order_by("row_number")
    if issue_filter == "issues":
        items_qs = items_qs.filter(is_valid=False) | batch.items.filter(has_duplicate_warning=True)
        items_qs = items_qs.order_by("row_number")
    elif issue_filter == "invalid":
        items_qs = items_qs.filter(is_valid=False)
    elif issue_filter == "duplicate":
        items_qs = items_qs.filter(has_duplicate_warning=True)
    elif issue_filter == "valid":
        items_qs = items_qs.filter(is_valid=True)

    paginator = Paginator(items_qs, 25)
    page_obj = paginator.get_page(request.GET.get("page", 1))

    return render(
        request,
        "data_mapping/validation_results.html",
        {
            "page_title": "Validasi Data Penerima Surat",
            "has_batch": True,
            "batch": batch,
            "source_type": batch.source_type,
            "page_obj": page_obj,
            "issue_filter": issue_filter,
            "preparation_error": preparation_error,
        },
    )


@login_required
def prepared_summary(request: HttpRequest) -> HttpResponse:
    """Ringkasan akhir data terstandarisasi yang siap diteruskan ke modul Generate Dokumen."""
    prepared_payload = get_prepared_data_for_generation(request)
    if prepared_payload is None:
        batch = (
            PreparedBatch.objects.filter(
                created_by=request.user,
                status=PreparedBatch.Status.READY,
            )
            .order_by("-updated_at")
            .first()
        )
        if batch is not None:
            selected_rows = list(
                batch.items.filter(is_selected=True, is_valid=True).values_list(
                    "row_number", flat=True
                )
            )
            if selected_rows:
                dataset = confirm_prepared_batch_for_generation(
                    batch=batch,
                    selected_row_numbers=selected_rows,
                    allow_confirmed_duplicates=True,
                )
                save_prepared_dataset_to_session(request, dataset)
                prepared_payload = dataset.to_dict()

    if prepared_payload is None:
        messages.info(
            request,
            "Belum ada data final yang dikonfirmasi. Silakan proses file Excel atau isi Input Manual terlebih dahulu.",
        )
        return redirect("data_mapping:validation_results")

    records = prepared_payload.get("records", [])
    paginator = Paginator(records, 25)
    page_obj = paginator.get_page(request.GET.get("page", 1))
    metadata = prepared_payload.get("metadata", {})

    return render(
        request,
        "data_mapping/prepared_summary.html",
        {
            "page_title": "Data Siap untuk Generate Dokumen",
            "metadata": metadata,
            "records_sample_json": json.dumps(records[:5], indent=2, ensure_ascii=False),
            "page_obj": page_obj,
            "total_records": len(records),
        },
    )
