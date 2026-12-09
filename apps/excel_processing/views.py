"""Views untuk modul Upload Excel, Smart Excel Reader, Preview Data, dan Riwayat Upload."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .forms import ExcelUploadForm, HeaderRowOverrideForm
from .models import ExcelSheet, ExcelUpload
from .services import (
    ExcelReadError,
    can_delete_upload,
    can_view_upload,
    delete_excel_upload,
    get_accessible_uploads_queryset,
    get_max_upload_size_bytes,
    get_parsed_excel_payload,
    process_uploaded_excel,
    reparse_sheet_with_header_row,
    select_sheet_for_upload,
)

ALLOWED_PAGE_SIZES = (15, 25, 50, 100)


def _get_authorized_upload(request: HttpRequest, pk: int) -> ExcelUpload:
    """Mengambil objek ExcelUpload dan memverifikasi hak akses lihat pengguna."""
    upload = get_object_or_404(
        ExcelUpload.objects.select_related("uploaded_by", "selected_sheet"),
        pk=pk,
    )
    if not can_view_upload(request.user, upload):
        raise PermissionDenied("Anda tidak memiliki akses untuk melihat file Excel ini.")
    return upload


@login_required
def index(request: HttpRequest) -> HttpResponse:
    """Halaman utama Upload Excel (drag & drop) beserta ringkasan riwayat terbaru."""
    if request.method == "POST":
        form = ExcelUploadForm(request.POST, request.FILES)
        if form.is_valid():
            upload = process_uploaded_excel(
                uploaded_file=form.cleaned_data["file"],
                user=request.user,
                request=request,
            )
            if upload.status == ExcelUpload.Status.PARSED:
                messages.success(
                    request,
                    f"File '{upload.original_filename}' berhasil diunggah dan dibaca ({upload.sheet_count} sheet).",
                )
                return redirect("excel_processing:detail", pk=upload.pk)

            messages.error(
                request,
                f"File '{upload.original_filename}' tersimpan, tetapi gagal dibaca: {upload.error_message}",
            )
            return redirect("excel_processing:detail", pk=upload.pk)
    else:
        form = ExcelUploadForm()

    recent_uploads = get_accessible_uploads_queryset(request.user)[:5]
    max_mb = get_max_upload_size_bytes() // (1024 * 1024)

    context = {
        "page_title": "Upload & Pembacaan Excel",
        "form": form,
        "recent_uploads": recent_uploads,
        "max_upload_mb": max_mb,
    }
    return render(request, "excel_processing/index.html", context)


@login_required
def history(request: HttpRequest) -> HttpResponse:
    """Halaman daftar riwayat file Excel yang pernah diunggah sesuai hak akses."""
    query = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "").strip()

    uploads_qs = get_accessible_uploads_queryset(request.user)
    if query:
        uploads_qs = uploads_qs.filter(
            Q(original_filename__icontains=query)
            | Q(uploaded_by__username__icontains=query)
            | Q(uploaded_by__first_name__icontains=query)
            | Q(uploaded_by__last_name__icontains=query)
        )
    if status_filter in {
        ExcelUpload.Status.PENDING,
        ExcelUpload.Status.PARSED,
        ExcelUpload.Status.FAILED,
    }:
        uploads_qs = uploads_qs.filter(status=status_filter)

    paginator = Paginator(uploads_qs, 10)
    page_obj = paginator.get_page(request.GET.get("page"))

    # Tandai izin hapus per item agar template tidak perlu memanggil logika akses
    for item in page_obj.object_list:
        item.user_can_delete = can_delete_upload(request.user, item)

    context = {
        "page_title": "Riwayat Upload Excel",
        "page_obj": page_obj,
        "query": query,
        "status_filter": status_filter,
        "status_choices": ExcelUpload.Status.choices,
    }
    return render(request, "excel_processing/history.html", context)


@login_required
def detail(request: HttpRequest, pk: int) -> HttpResponse:
    """Halaman detail workbook, pemilih sheet, deteksi header, dan preview data dengan pagination."""
    upload = _get_authorized_upload(request, pk)
    sheets = list(upload.sheets.order_by("sheet_index"))

    requested_sheet_id = request.GET.get("sheet")
    active_sheet: ExcelSheet | None = None
    if requested_sheet_id and requested_sheet_id.isdigit():
        active_sheet = next((s for s in sheets if s.pk == int(requested_sheet_id)), None)
    if active_sheet is None:
        active_sheet = upload.active_sheet

    row_query = request.GET.get("q", "").strip()
    try:
        page_size = int(request.GET.get("per_page", 15))
    except (TypeError, ValueError):
        page_size = 15
    if page_size not in ALLOWED_PAGE_SIZES:
        page_size = 15

    page_obj = None
    header_form = None
    if active_sheet is not None:
        rows_qs = active_sheet.rows.order_by("row_number")
        if row_query:
            needle = row_query.lower()
            filtered_rows = [
                row
                for row in rows_qs
                if any(needle in str(cell).lower() for cell in row.raw_cells if cell is not None)
            ]
            paginator = Paginator(filtered_rows, page_size)
        else:
            paginator = Paginator(rows_qs, page_size)
        page_obj = paginator.get_page(request.GET.get("page"))
        header_form = HeaderRowOverrideForm(
            initial={
                "sheet_id": active_sheet.pk,
                "header_row": active_sheet.header_row,
            }
        )

    context = {
        "page_title": f"Preview Excel — {upload.original_filename}",
        "upload": upload,
        "sheets": sheets,
        "active_sheet": active_sheet,
        "page_obj": page_obj,
        "row_query": row_query,
        "page_size": page_size,
        "allowed_page_sizes": ALLOWED_PAGE_SIZES,
        "header_form": header_form,
        "can_delete": can_delete_upload(request.user, upload),
    }
    return render(request, "excel_processing/detail.html", context)


@login_required
@require_POST
def select_sheet(request: HttpRequest, pk: int) -> HttpResponse:
    """Mengubah sheet aktif yang dipilih untuk diproses pada file Excel."""
    upload = _get_authorized_upload(request, pk)
    sheet_id_raw = request.POST.get("sheet_id", "")
    if not sheet_id_raw.isdigit():
        messages.error(request, "Pilihan sheet tidak valid.")
        return redirect("excel_processing:detail", pk=upload.pk)

    try:
        sheet = select_sheet_for_upload(upload, int(sheet_id_raw))
    except ExcelSheet.DoesNotExist:
        messages.error(request, "Sheet yang dipilih tidak ditemukan.")
        return redirect("excel_processing:detail", pk=upload.pk)

    messages.success(request, f"Sheet aktif diubah ke '{sheet.sheet_name}'.")
    return redirect("excel_processing:detail", pk=upload.pk)


@login_required
@require_POST
def update_header_row(request: HttpRequest, pk: int) -> HttpResponse:
    """Memperbarui posisi baris header secara manual dan membaca ulang data sheet."""
    upload = _get_authorized_upload(request, pk)
    form = HeaderRowOverrideForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Nomor baris header harus berupa angka positif minimal 1.")
        return redirect("excel_processing:detail", pk=upload.pk)

    sheet = get_object_or_404(ExcelSheet, pk=form.cleaned_data["sheet_id"], upload=upload)
    header_row = form.cleaned_data["header_row"]

    try:
        reparse_sheet_with_header_row(
            sheet=sheet,
            header_row=header_row,
            user=request.user,
            request=request,
        )
    except ExcelReadError as exc:
        messages.error(request, str(exc))
    else:
        messages.success(
            request,
            f"Header sheet '{sheet.sheet_name}' diperbarui ke baris {header_row} ({sheet.data_row_count} baris data).",
        )

    detail_url = reverse("excel_processing:detail", kwargs={"pk": upload.pk})
    return redirect(f"{detail_url}?sheet={sheet.pk}")


@login_required
@require_POST
def delete_upload(request: HttpRequest, pk: int) -> HttpResponse:
    """Menghapus file Excel dari riwayat dan storage sesuai aturan hak akses."""
    upload = get_object_or_404(ExcelUpload, pk=pk)
    if not can_delete_upload(request.user, upload):
        raise PermissionDenied("Anda tidak memiliki izin untuk menghapus file Excel ini.")

    filename = delete_excel_upload(upload, user=request.user, request=request)
    messages.success(request, f"File '{filename}' berhasil dihapus.")
    return redirect("excel_processing:history")


@login_required
def mapping_payload(request: HttpRequest, pk: int) -> JsonResponse:
    """Endpoint JSON internal berisi struktur kolom & baris Excel untuk modul Automatic Column Mapping."""
    upload = _get_authorized_upload(request, pk)
    if upload.status != ExcelUpload.Status.PARSED:
        return JsonResponse(
            {
                "detail": "File Excel belum berhasil dibaca.",
                "status": upload.status,
                "error_message": upload.error_message,
            },
            status=400,
        )

    sheet_id_param = request.GET.get("sheet")
    sheet_id = int(sheet_id_param) if sheet_id_param and sheet_id_param.isdigit() else None

    limit_param = request.GET.get("limit")
    limit = int(limit_param) if limit_param and limit_param.isdigit() else None

    try:
        payload = get_parsed_excel_payload(upload.pk, sheet_id=sheet_id, limit=limit)
    except ExcelSheet.DoesNotExist:
        return JsonResponse({"detail": "Sheet tidak ditemukan."}, status=404)

    return JsonResponse(payload)
