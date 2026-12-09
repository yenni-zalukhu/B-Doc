document.addEventListener("DOMContentLoaded", () => {
  const container = document.getElementById("manualRowsContainer");
  const addBtn = document.getElementById("addManualRowBtn");
  const resetBtn = document.getElementById("resetManualFormBtn");
  const emptyTemplate = document.getElementById("manualEmptyFormTemplate");
  const totalFormsInput = document.getElementById("id_companies-TOTAL_FORMS");
  const previewBody = document.getElementById("manualPreviewBody");
  const previewCount = document.getElementById("manualPreviewCount");
  const form = document.getElementById("manualEntryForm");
  const clientAlert = document.getElementById("clientValidationAlert");
  const clientMessage = document.getElementById("clientValidationMessage");

  if (!container || !addBtn || !form || !totalFormsInput || !emptyTemplate) {
    return;
  }

  function getActiveRows() {
    return Array.from(container.querySelectorAll(".manual-entry-row")).filter(
      (row) => !row.classList.contains("d-none")
    );
  }

  function refreshRowNumbersAndPreview() {
    const activeRows = getActiveRows();
    if (previewBody) {
      previewBody.innerHTML = "";
    }

    let filledCount = 0;
    activeRows.forEach((row, idx) => {
      const num = idx + 1;
      row.dataset.rowIndex = String(num);
      const badge = row.querySelector(".row-number-badge");
      if (badge) {
        badge.textContent = `Data Perusahaan #${num}`;
      }
      const removeBtn = row.querySelector(".btn-remove-manual-row");
      if (removeBtn) {
        removeBtn.disabled = activeRows.length <= 1;
      }

      const nameInput = row.querySelector(".manual-name-input");
      const addrInput = row.querySelector(".manual-address-input");
      const nameVal = nameInput ? nameInput.value.trim() : "";
      const addrVal = addrInput ? addrInput.value.trim() : "";
      if (nameVal || addrVal) {
        filledCount += 1;
      }

      if (previewBody && (nameVal || addrVal)) {
        const isRowValid = Boolean(nameVal && addrVal);
        const tr = document.createElement("tr");

        const tdNum = document.createElement("td");
        tdNum.className = "text-muted";
        tdNum.textContent = String(filledCount);

        const tdName = document.createElement("td");
        tdName.textContent = nameVal || "(Belum diisi)";
        if (!nameVal) tdName.className = "text-danger fst-italic";

        const tdAddr = document.createElement("td");
        tdAddr.textContent = addrVal || "(Belum diisi)";
        if (!addrVal) tdAddr.className = "text-danger fst-italic";

        const tdStatus = document.createElement("td");
        const statusSpan = document.createElement("span");
        statusSpan.className = isRowValid
          ? "badge bg-success-subtle text-success-emphasis border border-success-subtle"
          : "badge bg-warning-subtle text-warning-emphasis border border-warning-subtle";
        statusSpan.textContent = isRowValid ? "Valid" : "Perlu Dilengkapi";
        tdStatus.appendChild(statusSpan);

        tr.appendChild(tdNum);
        tr.appendChild(tdName);
        tr.appendChild(tdAddr);
        tr.appendChild(tdStatus);
        previewBody.appendChild(tr);
      }
    });

    if (previewBody && filledCount === 0) {
      previewBody.innerHTML = `
        <tr>
          <td colspan="4" class="text-center text-muted py-3">
            Belum ada data perusahaan. Silakan tambahkan data secara manual.
          </td>
        </tr>
      `;
    }

    if (previewCount) {
      previewCount.textContent = `${filledCount} Baris`;
    }
  }

  addBtn.addEventListener("click", () => {
    const formIndex = parseInt(totalFormsInput.value, 10) || 0;
    const html = emptyTemplate.innerHTML
      .replace(/__prefix__/g, String(formIndex))
      .replace(/__NUM__/g, String(getActiveRows().length + 1));

    const wrapper = document.createElement("div");
    wrapper.innerHTML = html.trim();
    const newRow = wrapper.firstElementChild;
    if (newRow) {
      container.appendChild(newRow);
      totalFormsInput.value = String(formIndex + 1);
      refreshRowNumbersAndPreview();
      const firstInput = newRow.querySelector(".manual-name-input");
      if (firstInput) firstInput.focus();
    }
  });

  container.addEventListener("click", (event) => {
    const removeBtn = event.target.closest(".btn-remove-manual-row");
    if (!removeBtn) return;
    const activeRows = getActiveRows();
    if (activeRows.length <= 1) return;

    const row = removeBtn.closest(".manual-entry-row");
    if (!row) return;

    const nameVal = row.querySelector(".manual-name-input")?.value.trim();
    const addrVal = row.querySelector(".manual-address-input")?.value.trim();
    if ((nameVal || addrVal) && !window.confirm("Hapus kartu data perusahaan ini?")) {
      return;
    }

    const deleteCheckbox = row.querySelector("input[type='checkbox'][name$='-DELETE']");
    if (deleteCheckbox) {
      deleteCheckbox.checked = true;
      row.classList.add("d-none");
    } else {
      row.remove();
    }
    refreshRowNumbersAndPreview();
  });

  if (resetBtn) {
    resetBtn.addEventListener("click", (event) => {
      const hasContent = getActiveRows().some((row) => {
        const n = row.querySelector(".manual-name-input")?.value.trim();
        const a = row.querySelector(".manual-address-input")?.value.trim();
        return Boolean(n || a);
      });
      if (hasContent && !window.confirm("Reset seluruh isi formulir input manual?")) {
        event.preventDefault();
      }
    });
  }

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

    const activeRows = getActiveRows();
    const invalidIndexes = [];
    activeRows.forEach((row, idx) => {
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
        clientMessage.textContent = `Nama Perusahaan/Instansi dan Alamat wajib diisi pada Data Perusahaan #${invalidIndexes.join(", #")}.`;
        clientAlert.classList.remove("d-none");
      }
    } else if (clientAlert) {
      clientAlert.classList.add("d-none");
    }
  });

  refreshRowNumbersAndPreview();
});
