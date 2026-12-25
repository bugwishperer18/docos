const input = document.querySelector("#pdfs");
const list = document.querySelector("#file-list");
const empty = document.querySelector("#empty-state");
const fileCount = document.querySelector("#file-count");
const summaryDocs = document.querySelector("#summary-docs");
const summarySize = document.querySelector("#summary-size");
const summaryToc = document.querySelector("#summary-toc");
const tocInput = document.querySelector('input[name="toc"]');
const buildButton = document.querySelector("#build-button");

let rows = [];

if (input) {

function titleFromFile(name) {
  const stem = name.replace(/\.pdf$/i, "").replace(/[-_]+/g, " ").trim();
  return stem.replace(/\b\w/g, (letter) => letter.toUpperCase()) || "Document";
}

function defaultHeader(name, index) {
  const marker = index <= 26 ? String.fromCharCode(64 + index) : index;
  return `Annexure ${marker} - ${titleFromFile(name)}`;
}

function fileLabel(count) {
  return `${count} ${count === 1 ? "file" : "files"}`;
}

function formatBytes(bytes) {
  if (!bytes) return "0 KB";
  const units = ["B", "KB", "MB", "GB"];
  const exponent = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const value = bytes / 1024 ** exponent;
  return `${value >= 10 || exponent === 0 ? value.toFixed(0) : value.toFixed(1)} ${units[exponent]}`;
}

function syncFileInput() {
  const transfer = new DataTransfer();
  rows.forEach((row) => transfer.items.add(row.file));
  input.files = transfer.files;
}

function updateSummary() {
  const count = rows.length;
  const totalSize = rows.reduce((sum, row) => sum + row.file.size, 0);
  fileCount.textContent = fileLabel(count);
  summaryDocs.textContent = count;
  summarySize.textContent = formatBytes(totalSize);
  summaryToc.textContent = tocInput.checked ? "On" : "Off";
  buildButton.disabled = count === 0;
}

function moveRow(from, to) {
  if (to < 0 || to >= rows.length) return;
  const [item] = rows.splice(from, 1);
  rows.splice(to, 0, item);
  syncFileInput();
  rows.forEach((row, index) => {
    if (!row.header) row.header = defaultHeader(row.name, index + 1);
  });
  renderRows();
}

function removeRow(index) {
  rows.splice(index, 1);
  syncFileInput();
  renderRows();
}

function renderRows() {
  list.innerHTML = "";
  empty.hidden = rows.length > 0;

  rows.forEach((row, index) => {
    const item = document.createElement("li");
    item.className = "file-row";

    const position = document.createElement("div");
    position.className = "position";
    position.textContent = index + 1;

    const filename = document.createElement("div");
    filename.className = "filename";
    const filenameStrong = document.createElement("strong");
    filenameStrong.textContent = row.name;
    const filenameMeta = document.createElement("span");
    filenameMeta.textContent = `PDF, ${formatBytes(row.file.size)}`;
    filename.append(filenameStrong, filenameMeta);

    const orderInput = document.createElement("input");
    orderInput.type = "hidden";
    orderInput.name = "order[]";
    orderInput.value = row.name;

    const label = document.createElement("label");
    label.className = "header-field";
    const labelText = document.createElement("span");
    labelText.textContent = "Stamped header";
    const headerInput = document.createElement("input");
    headerInput.type = "text";
    headerInput.name = "header[]";
    headerInput.value = row.header || defaultHeader(row.name, index + 1);
    headerInput.addEventListener("input", () => {
      row.header = headerInput.value;
    });
    label.append(labelText, headerInput);

    const actions = document.createElement("div");
    actions.className = "row-actions";

    const up = document.createElement("button");
    up.type = "button";
    up.className = "icon-button";
    up.textContent = "↑";
    up.title = "Move up";
    up.setAttribute("aria-label", `Move ${row.name} up`);
    up.disabled = index === 0;
    up.addEventListener("click", () => moveRow(index, index - 1));

    const down = document.createElement("button");
    down.type = "button";
    down.className = "icon-button";
    down.textContent = "↓";
    down.title = "Move down";
    down.setAttribute("aria-label", `Move ${row.name} down`);
    down.disabled = index === rows.length - 1;
    down.addEventListener("click", () => moveRow(index, index + 1));

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "icon-button danger-button";
    remove.textContent = "×";
    remove.title = "Remove";
    remove.setAttribute("aria-label", `Remove ${row.name}`);
    remove.addEventListener("click", () => removeRow(index));

    actions.append(up, down, remove);
    item.append(position, filename, label, actions, orderInput);
    list.append(item);
  });

  updateSummary();
}

function setFiles(files) {
  const pdfs = Array.from(files).filter((file) => file.name.toLowerCase().endsWith(".pdf"));
  rows = pdfs.map((file, index) => ({
    file,
    name: file.name,
    header: defaultHeader(file.name, index + 1),
  }));
  syncFileInput();
  renderRows();
}

input.addEventListener("change", () => {
  setFiles(input.files);
});

tocInput.addEventListener("change", updateSummary);

renderRows();
}
