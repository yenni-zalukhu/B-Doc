document.addEventListener("DOMContentLoaded", function () {
  initExcelDropzone();
  initDeleteConfirmModal();
});

function initExcelDropzone() {
  const form = document.getElementById("excelUploadForm");
  const dropzone = document.getElementById("excelDropzone");
  const fileInput = document.getElementById("excelFileInput");
  const browseBtn = document.getElementById("excelBrowseBtn");
  const selectedBox = document.getElementById("selectedFileBox");
  const selectedNameEl = document.getElementById("selectedFileName");
  const selectedSizeEl = document.getElementById("selectedFileSize");
  const clearBtn = document.getElementById("clearSelectedFileBtn");
  const clientErrorEl = document.getElementById("excelClientError");
  const submitBtn = document.getElementById("excelSubmitBtn");

  if (!form || !dropzone || !fileInput) {
    return;
  }

  const maxSizeMb = Number(dropzone.dataset.maxMb || "10");
  const maxBytes = maxSizeMb * 1024 * 1024;
  const allowedExtensions = [".xlsx", ".xls"];

  function formatBytes(bytes) {
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
    return (bytes / (1024 * 1024)).toFixed(2) + " MB";
  }

  function showClientError(message) {
    if (!clientErrorEl) return;
    clientErrorEl.textContent = message;
    clientErrorEl.classList.remove("d-none");
  }

  function hideClientError() {
    if (!clientErrorEl) return;
    clientErrorEl.textContent = "";
    clientErrorEl.classList.add("d-none");
  }

  function resetSelection() {
    fileInput.value = "";
    if (selectedBox) selectedBox.classList.add("d-none");
    if (submitBtn) submitBtn.disabled = true;
    hideClientError();
  }

  function validateAndPreviewFile(file) {
    hideClientError();
    if (!file) {
      resetSelection();
      return false;
    }

    const lowerName = file.name.toLowerCase();
    const hasValidExt = allowedExtensions.some((ext) => lowerName.endsWith(ext));
    if (!hasValidExt) {
      resetSelection();
      showClientError("Format file tidak valid. Hanya file .xlsx atau .xls yang diperbolehkan.");
      return false;
    }

    if (file.size <= 0) {
      resetSelection();
      showClientError("File Excel kosong (0 byte).");
      return false;
    }

    if (file.size > maxBytes) {
      resetSelection();
      showClientError("Ukuran file melebihi batas maksimal " + maxSizeMb + " MB.");
      return false;
    }

    if (selectedNameEl) selectedNameEl.textContent = file.name;
    if (selectedSizeEl) selectedSizeEl.textContent = formatBytes(file.size);
    if (selectedBox) selectedBox.classList.remove("d-none");
    if (submitBtn) submitBtn.disabled = false;
    return true;
  }

  dropzone.addEventListener("click", function (event) {
    if (event.target.closest("#clearSelectedFileBtn")) {
      return;
    }
    fileInput.click();
  });

  if (browseBtn) {
    browseBtn.addEventListener("click", function (event) {
      event.stopPropagation();
      fileInput.click();
    });
  }

  if (clearBtn) {
    clearBtn.addEventListener("click", function (event) {
      event.stopPropagation();
      resetSelection();
    });
  }

  fileInput.addEventListener("change", function () {
    const file = fileInput.files && fileInput.files[0];
    validateAndPreviewFile(file);
  });

  ["dragenter", "dragover"].forEach(function (evtName) {
    dropzone.addEventListener(evtName, function (event) {
      event.preventDefault();
      event.stopPropagation();
      dropzone.classList.add("is-dragover");
    });
  });

  ["dragleave", "dragend"].forEach(function (evtName) {
    dropzone.addEventListener(evtName, function (event) {
      event.preventDefault();
      event.stopPropagation();
      dropzone.classList.remove("is-dragover");
    });
  });

  dropzone.addEventListener("drop", function (event) {
    event.preventDefault();
    event.stopPropagation();
    dropzone.classList.remove("is-dragover");

    const droppedFiles = event.dataTransfer && event.dataTransfer.files;
    if (!droppedFiles || droppedFiles.length === 0) {
      return;
    }

    const file = droppedFiles[0];
    if (!validateAndPreviewFile(file)) {
      return;
    }

    try {
      const dt = new DataTransfer();
      dt.items.add(file);
      fileInput.files = dt.files;
    } catch (e) {
      // Fallback jika browser membatasi assignment FileList
    }
  });

  form.addEventListener("submit", function (event) {
    const file = fileInput.files && fileInput.files[0];
    if (!validateAndPreviewFile(file)) {
      event.preventDefault();
      return;
    }
    if (submitBtn) {
      submitBtn.disabled = true;
      submitBtn.innerHTML =
        '<span class="spinner-border spinner-border-sm me-2" role="status" aria-hidden="true"></span>Membaca Excel...';
    }
  });
}

function initDeleteConfirmModal() {
  const modalEl = document.getElementById("deleteUploadModal");
  if (!modalEl) return;

  modalEl.addEventListener("show.bs.modal", function (event) {
    const triggerBtn = event.relatedTarget;
    if (!triggerBtn) return;

    const deleteUrl = triggerBtn.getAttribute("data-delete-url");
    const filename = triggerBtn.getAttribute("data-filename");

    const modalForm = document.getElementById("deleteUploadForm");
    const filenameTarget = document.getElementById("deleteModalFilename");

    if (modalForm && deleteUrl) {
      modalForm.setAttribute("action", deleteUrl);
    }
    if (filenameTarget && filename) {
      filenameTarget.textContent = filename;
    }
  });
}
