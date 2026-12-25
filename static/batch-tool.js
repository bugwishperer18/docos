function formatBatchBytes(bytes) {
  if (!bytes) return "0 KB";
  const units = ["B", "KB", "MB", "GB"];
  const exponent = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const value = bytes / 1024 ** exponent;
  return `${value >= 10 || exponent === 0 ? value.toFixed(0) : value.toFixed(1)} ${units[exponent]}`;
}

function syncEntitlements() {
  const token = localStorage.getItem("docos:entitlement") || "";
  document.querySelectorAll("[data-entitlement-field]").forEach((field) => {
    field.value = token;
  });
  const proActive = localStorage.getItem("docos:pro") === "active" && token.length > 0;
  document.querySelectorAll("[data-pro-gate]").forEach((gate) => {
    gate.hidden = proActive;
  });
  document.querySelectorAll("[data-pro-submit]").forEach((button) => {
    button.disabled = !canRun(button.form) || button.dataset.engineUnavailable === "true";
  });
}

// A form without a visible gate is open to everyone. During the free offer only Watch Folder keeps its gate.
function canRun(form) {
  return !form.querySelector("[data-pro-gate]:not([hidden])");
}

function setupBatchFileList(config) {
  const input = document.querySelector(config.input);
  const list = document.querySelector(config.list);
  const empty = document.querySelector(config.empty);
  const count = document.querySelector(config.count);
  const dropzone = document.querySelector(config.dropzone);
  const buildButton = document.querySelector(config.buildButton);
  const summaryCount = document.querySelector(config.summaryCount);
  const summarySize = document.querySelector(config.summarySize);
  let files = [];

  if (!input) return;

  function syncInput() {
    const transfer = new DataTransfer();
    files.forEach((file) => transfer.items.add(file));
    input.files = transfer.files;
  }

  function updateSummary() {
    const totalSize = files.reduce((sum, file) => sum + file.size, 0);
    syncEntitlements();
    count.textContent = `${files.length} ${files.length === 1 ? "PDF" : "PDFs"}`;
    summaryCount.textContent = files.length;
    summarySize.textContent = formatBatchBytes(totalSize);
    buildButton.disabled = files.length === 0 || !canRun(buildButton.form) || buildButton.dataset.engineUnavailable === "true";
  }

  function renderFiles() {
    list.innerHTML = "";
    empty.hidden = files.length > 0;
    files.forEach((file, index) => {
      const row = document.createElement("li");
      row.className = "file-row image-row";

      const position = document.createElement("div");
      position.className = "position";
      position.textContent = index + 1;

      const filename = document.createElement("div");
      filename.className = "filename";
      const name = document.createElement("strong");
      name.textContent = file.name;
      const meta = document.createElement("span");
      meta.textContent = `PDF, ${formatBatchBytes(file.size)}`;
      filename.append(name, meta);

      row.append(position, filename);
      list.append(row);
    });
    updateSummary();
  }

  function setFiles(selectedFiles) {
    files = Array.from(selectedFiles)
      .filter((file) => file.name.toLowerCase().endsWith(".pdf"))
      .slice(0, 25);
    syncInput();
    renderFiles();
  }

  input.addEventListener("change", () => setFiles(input.files));

  ["dragenter", "dragover"].forEach((eventName) => {
    dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropzone.classList.add("is-dragging");
    });
  });

  ["dragleave", "drop"].forEach((eventName) => {
    dropzone.addEventListener(eventName, (event) => {
      event.preventDefault();
      dropzone.classList.remove("is-dragging");
    });
  });

  dropzone.addEventListener("drop", (event) => {
    if (!event.dataTransfer?.files?.length) return;
    input.files = event.dataTransfer.files;
    setFiles(event.dataTransfer.files);
    window.DocOSPreview?.render(input);
    window.DocOSFilenames?.update(input);
  });

  window.addEventListener("storage", updateSummary);
  renderFiles();
}

setupBatchFileList({
  input: "#batch-pdfs",
  list: "#batch-list",
  empty: "#batch-empty-state",
  count: "#batch-count",
  dropzone: "#batch-dropzone",
  buildButton: "#batch-build-button",
  summaryCount: "#batch-summary-count",
  summarySize: "#batch-summary-size",
});

setupBatchFileList({
  input: "#stamp-batch-pdfs",
  list: "#stamp-batch-list",
  empty: "#stamp-batch-empty-state",
  count: "#stamp-batch-count",
  dropzone: "#stamp-batch-dropzone",
  buildButton: "#stamp-batch-build-button",
  summaryCount: "#stamp-batch-summary-count",
  summarySize: "#stamp-batch-summary-size",
});

setupBatchFileList({
  input: "#convert-batch-pdfs",
  list: "#convert-batch-list",
  empty: "#convert-batch-empty-state",
  count: "#convert-batch-count",
  dropzone: "#convert-batch-dropzone",
  buildButton: "#convert-batch-build-button",
  summaryCount: "#convert-batch-summary-count",
  summarySize: "#convert-batch-summary-size",
});

setupBatchFileList({
  input: "#organize-batch-pdfs",
  list: "#organize-batch-list",
  empty: "#organize-batch-empty-state",
  count: "#organize-batch-count",
  dropzone: "#organize-batch-dropzone",
  buildButton: "#organize-batch-build-button",
  summaryCount: "#organize-batch-summary-count",
  summarySize: "#organize-batch-summary-size",
});

setupBatchFileList({
  input: "#lock-batch-pdfs",
  list: "#lock-batch-list",
  empty: "#lock-batch-empty-state",
  count: "#lock-batch-count",
  dropzone: "#lock-batch-dropzone",
  buildButton: "#lock-batch-build-button",
  summaryCount: "#lock-batch-summary-count",
  summarySize: "#lock-batch-summary-size",
});

setupBatchFileList({
  input: "#ocr-batch-pdfs",
  list: "#ocr-batch-list",
  empty: "#ocr-batch-empty-state",
  count: "#ocr-batch-count",
  dropzone: "#ocr-batch-dropzone",
  buildButton: "#ocr-batch-build-button",
  summaryCount: "#ocr-batch-summary-count",
  summarySize: "#ocr-batch-summary-size",
});
