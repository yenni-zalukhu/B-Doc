document.addEventListener("DOMContentLoaded", function () {
  const selects = Array.from(document.querySelectorAll(".mapping-select"));
  if (!selects.length) {
    return;
  }

  const requiredFields = window.BDOC_REQUIRED_FIELDS || [];
  let isDirty = false;

  const mappedCountEl = document.getElementById("mappedCountValue");
  const unmappedCountEl = document.getElementById("unmappedRequiredCountValue");
  const reviewCountEl = document.getElementById("reviewCountValue");
  const unmappedListEl = document.getElementById("unmappedRequiredList");
  const duplicateAlertEl = document.getElementById("duplicateWarningAlert");
  const duplicateTextEl = document.getElementById("duplicateWarningText");
  const proceedBtn = document.getElementById("proceedValidationBtn");
  const overallStatusBadge = document.getElementById("overallMappingStatusBadge");
  const saveBtn = document.getElementById("saveMappingBtn");
  const form = document.getElementById("columnMappingForm");

  function setRowStatus(row, statusText, statusClass, methodText) {
    const statusBadge = row.querySelector(".row-status-badge");
    const methodBadge = row.querySelector(".row-method-badge");
    if (statusBadge) {
      statusBadge.className = "badge row-status-badge " + statusClass;
      statusBadge.textContent = statusText;
    }
    if (methodBadge && methodText) {
      methodBadge.textContent = methodText;
    }
  }

  function updateRowVisual(select) {
    const row = select.closest("tr");
    if (!row) {
      return;
    }
    const recommended = row.dataset.recommendedField || "";
    const initialStatus = row.dataset.initialStatus || "unmatched";
    const initialMethod = row.dataset.initialMethod || "unmatched";
    const current = select.value;

    if (current !== recommended) {
      if (current === "") {
        setRowStatus(
          row,
          "Belum Dipetakan",
          "bg-secondary-subtle text-secondary-emphasis border border-secondary-subtle",
          "unmatched"
        );
      } else {
        setRowStatus(
          row,
          "Diubah Manual",
          "bg-primary-subtle text-primary-emphasis border border-primary-subtle",
          "manual"
        );
      }
      return;
    }

    if (initialStatus === "matched") {
      setRowStatus(
        row,
        "Terpetakan Otomatis",
        "bg-success-subtle text-success-emphasis border border-success-subtle",
        initialMethod
      );
    } else if (initialStatus === "manual_review") {
      setRowStatus(
        row,
        "Perlu Review Manual",
        "bg-warning-subtle text-warning-emphasis border border-warning-subtle",
        initialMethod
      );
    } else {
      setRowStatus(
        row,
        "Belum Dipetakan",
        "bg-secondary-subtle text-secondary-emphasis border border-secondary-subtle",
        initialMethod
      );
    }
  }

  function refreshState(changedSelect) {
    const selectedCounts = {};
    selects.forEach(function (sel) {
      if (sel.value) {
        selectedCounts[sel.value] = (selectedCounts[sel.value] || 0) + 1;
      }
    });

    // Cegah duplikasi saat pengguna memilih field yang sudah dipakai kolom lain
    if (changedSelect && changedSelect.value) {
      const chosenOpt = changedSelect.selectedOptions[0];
      const allowMultiple = chosenOpt && chosenOpt.dataset.allowMultiple === "true";
      if (!allowMultiple && selectedCounts[changedSelect.value] > 1) {
        const label = chosenOpt.dataset.label || changedSelect.value;
        if (duplicateAlertEl && duplicateTextEl) {
          duplicateTextEl.textContent =
            "Field '" + label + "' sudah dipetakan ke kolom lain. Pilih kolom lain atau kosongkan terlebih dahulu.";
          duplicateAlertEl.classList.remove("d-none");
        }
        changedSelect.value = "";
        updateRowVisual(changedSelect);
        refreshState(null);
        return;
      }
    }

    if (duplicateAlertEl) {
      duplicateAlertEl.classList.add("d-none");
    }

    // Nonaktifkan opsi yang sudah dipilih di dropdown lain agar tidak terjadi duplikasi
    const usedValues = new Set(selects.map((s) => s.value).filter(Boolean));
    selects.forEach(function (sel) {
      Array.from(sel.options).forEach(function (opt) {
        if (!opt.value) {
          return;
        }
        const allowMultiple = opt.dataset.allowMultiple === "true";
        opt.disabled = !allowMultiple && usedValues.has(opt.value) && sel.value !== opt.value;
      });
    });

    // Hitung ulang ringkasan & field wajib belum dipetakan
    const missingRequired = requiredFields.filter((f) => !usedValues.has(f.key));
    const reviewCount = Array.from(document.querySelectorAll(".row-status-badge")).filter(
      (el) => el.textContent.trim() === "Perlu Review Manual"
    ).length;

    if (mappedCountEl) {
      mappedCountEl.textContent = String(usedValues.size);
    }
    if (unmappedCountEl) {
      unmappedCountEl.textContent = String(missingRequired.length);
      unmappedCountEl.className =
        "h5 fw-bold mb-0 " + (missingRequired.length > 0 ? "text-danger" : "text-success");
    }
    if (reviewCountEl) {
      reviewCountEl.textContent = String(reviewCount);
    }

    if (unmappedListEl) {
      if (missingRequired.length > 0) {
        unmappedListEl.innerHTML = missingRequired
          .map(
            (f) =>
              '<span class="badge bg-danger-subtle text-danger-emphasis border border-danger-subtle px-3 py-2">' +
              '<i class="bi bi-exclamation-circle me-1"></i>' +
              f.label +
              " (<code>" +
              f.key +
              "</code>)</span>"
          )
          .join("");
      } else {
        unmappedListEl.innerHTML =
          '<span class="badge bg-success-subtle text-success-emphasis border border-success-subtle px-3 py-2">' +
          '<i class="bi bi-check-circle me-1"></i>Seluruh field wajib telah dipetakan.</span>';
      }
    }

    const canProceed = Boolean(window.BDOC_IS_SAVED) && !isDirty && missingRequired.length === 0;
    if (proceedBtn) {
      proceedBtn.disabled = !canProceed;
    }

    if (overallStatusBadge && isDirty) {
      overallStatusBadge.className = "badge bg-warning text-dark";
      overallStatusBadge.textContent = "Perubahan Belum Disimpan";
    }
  }

  selects.forEach(function (select) {
    select.addEventListener("change", function () {
      isDirty = true;
      updateRowVisual(select);
      refreshState(select);
    });
  });

  document.querySelectorAll(".btn-restore-row").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const idx = btn.dataset.rowIndex;
      const row = document.querySelector('tr[data-row-index="' + idx + '"]');
      const select = document.querySelector('.mapping-select[data-row-index="' + idx + '"]');
      if (!row || !select) {
        return;
      }
      isDirty = true;
      select.value = row.dataset.recommendedField || "";
      updateRowVisual(select);
      refreshState(select);
    });
  });

  document.querySelectorAll(".btn-clear-row").forEach(function (btn) {
    btn.addEventListener("click", function () {
      const idx = btn.dataset.rowIndex;
      const select = document.querySelector('.mapping-select[data-row-index="' + idx + '"]');
      if (!select) {
        return;
      }
      isDirty = true;
      select.value = "";
      updateRowVisual(select);
      refreshState(null);
    });
  });

  if (form && saveBtn) {
    form.addEventListener("submit", function (event) {
      const submitter = event.submitter;
      if (submitter && submitter.value === "save") {
        saveBtn.innerHTML =
          '<span class="spinner-border spinner-border-sm me-1" role="status" aria-hidden="true"></span>Menyimpan...';
      }
    });
  }

  refreshState(null);
});
