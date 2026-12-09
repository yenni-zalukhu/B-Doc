document.addEventListener("DOMContentLoaded", () => {
  const container = document.getElementById("manualRowsContainer");
  const addBtn = document.getElementById("addManualRowBtn");
  const previewBody = document.getElementById("manualPreviewBody");
  const previewCount = document.getElementById("manualPreviewCount");
  const form = document.getElementById("manualEntryForm");
  const clientAlert = document.getElementById("clientValidationAlert");
  const clientMessage = document.getElementById("clientValidationMessage");

  if (!container || !addBtn || !form) {
    return;
  }

  function createRowElement(index, nameVal = "", addrVal = "") {
    const wrapper = document.createElement("div");
    wrapper.className = "manual-entry-row border rounded-3 p-3 bg-light";
    wrapper.dataset.rowIndex = String(index);
    wrapper.innerHTML = `
      <div class="d-flex justify-content-between align-items-center mb-2">
        <span class="badge bg-secondary row-number-badge">Data #${index}</span>
        <button type="button" class="btn btn-outline-danger btn-sm btn-remove-manual-row" title="Hapus baris">
          <i class="bi bi-trash me-1"></i>Hapus
        </button>
      </div>
      <div class="row g-3">
        <div class="col-md-5">
          <label class="form-label small fw-semibold">Nama Perusahaan / Instansi <span class="text-danger">*</span></label>
          <input type="text" name="nama_instansi" class="form-control manual-name-input" placeholder="Masukkan nama perusahaan atau instansi" required>
        </div>
        <div class="col-md-7">
          <label class="form-label small fw-semibold">Alamat <span class="text-danger">*</span></label>
          <input type="text" name="alamat" class="form-control manual-address-input" placeholder="Masukkan alamat lengkap perusahaan atau instansi" required>
        </div>
      </div>
    `;
    wrapper.querySelector(".manual-name-input").value = nameVal;
    wrapper.querySelector(".manual-address-input").value = addrVal;
    return wrapper;
  }

  function refreshRowNumbersAndPreview() {
    const rows = Array.from(container.querySelectorAll(".manual-entry-row"));
    if (previewBody) {
      previewBody.innerHTML = "";
    }

    rows.forEach((row, idx) => {
      const num = idx + 1;
      row.dataset.rowIndex = String(num);
      const badge = row.querySelector(".row-number-badge");
      if (badge) {
        badge.textContent = `Data #${num}`;
      }
      const removeBtn = row.querySelector(".btn-remove-manual-row");
      if (removeBtn) {
        removeBtn.disabled = rows.length <= 1;
      }

      if (previewBody) {
        const nameInput = row.querySelector(".manual-name-input");
        const addrInput = row.querySelector(".manual-address-input");
        const nameVal = nameInput ? nameInput.value.trim() : "";
        const addrVal = addrInput ? addrInput.value.trim() : "";

        const tr = document.createElement("tr");
        const tdNum = document.createElement("td");
        tdNum.className = "text-muted";
        tdNum.textContent = String(num);

        const tdName = document.createElement("td");
        tdName.textContent = nameVal || "(belum diisi)";
        if (!nameVal) tdName.className = "text-muted fst-italic";

        const tdAddr = document.createElement("td");
        tdAddr.textContent = addrVal || "(belum diisi)";
        if (!addrVal) tdAddr.className = "text-muted fst-italic";

        tr.appendChild(tdNum);
        tr.appendChild(tdName);
        tr.appendChild(tdAddr);
        previewBody.appendChild(tr);
      }
    });

    if (previewCount) {
      previewCount.textContent = `${rows.length} Baris`;
    }
  }

  addBtn.addEventListener("click", () => {
    const nextIndex = container.querySelectorAll(".manual-entry-row").length + 1;
    const newRow = createRowElement(nextIndex);
    container.appendChild(newRow);
    refreshRowNumbersAndPreview();
    const firstInput = newRow.querySelector(".manual-name-input");
    if (firstInput) firstInput.focus();
  });

  container.addEventListener("click", (event) => {
    const removeBtn = event.target.closest(".btn-remove-manual-row");
    if (!removeBtn) return;
    const rows = container.querySelectorAll(".manual-entry-row");
    if (rows.length <= 1) return;
    const row = removeBtn.closest(".manual-entry-row");
    if (row) {
      row.remove();
      refreshRowNumbersAndPreview();
    }
  });

  container.addEventListener("input", (event) => {
    if (event.target.matches(".manual-name-input, .manual-address-input")) {
      event.target.classList.remove("is-invalid");
      refreshRowNumbersAndPreview();
    }
  });

  form.addEventListener("submit", (event) => {
    const submitter = event.submitter;
    if (submitter && submitter.value === "reset") {
      return;
    }

    const rows = Array.from(container.querySelectorAll(".manual-entry-row"));
    const invalidIndexes = [];
    rows.forEach((row, idx) => {
      const nameInput = row.querySelector(".manual-name-input");
      const addrInput = row.querySelector(".manual-address-input");
      const nameOk = Boolean(nameInput && nameInput.value.trim());
      const addrOk = Boolean(addrInput && addrInput.value.trim());
      if (nameInput) nameInput.classList.toggle("is-invalid", !nameOk);
      if (addrInput) addrInput.classList.toggle("is-invalid", !addrOk);
      if (!nameOk || !addrOk) {
        invalidIndexes.push(idx + 1);
      }
    });

    if (invalidIndexes.length > 0) {
      event.preventDefault();
      if (clientAlert && clientMessage) {
        clientMessage.textContent = `Nama Perusahaan/Instansi dan Alamat wajib diisi pada baris ke-${invalidIndexes.join(", ")}.`;
        clientAlert.classList.remove("d-none");
      }
    } else if (clientAlert) {
      clientAlert.classList.add("d-none");
    }
  });

  refreshRowNumbersAndPreview();
});
