const joinInput = document.querySelector("#join-pdfs");
const joinList = document.querySelector("#join-list");
const joinEmpty = document.querySelector("#join-empty-state");
const joinCount = document.querySelector("#join-count");
const joinBuildButton = document.querySelector("#join-build-button");

let pdfs = [];

function formatBytes(bytes) {
  if (!bytes) return "0 KB";
  const units = ["B", "KB", "MB", "GB"];
  const exponent = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const value = bytes / 1024 ** exponent;
  return `${value >= 10 || exponent === 0 ? value.toFixed(0) : value.toFixed(1)} ${units[exponent]}`;
}

function syncJoinInput() {
  const transfer = new DataTransfer();
  pdfs.forEach((item) => transfer.items.add(item.file));
  joinInput.files = transfer.files;
}

function updateJoinSummary() {
  joinCount.textContent = `${pdfs.length} ${pdfs.length === 1 ? "PDF" : "PDFs"}`;
  // Without the browser tools, the button would upload the files, so keep it off.
  joinBuildButton.disabled = pdfs.length === 0 || !window.DocOSLocalTools;
}

function movePdf(from, to) {
  if (to < 0 || to >= pdfs.length) return;
  const [item] = pdfs.splice(from, 1);
  pdfs.splice(to, 0, item);
  syncJoinInput();
  renderPdfs();
}

function removePdf(index) {
  pdfs.splice(index, 1);
  syncJoinInput();
  renderPdfs();
}

function renderPdfs() {
  joinList.innerHTML = "";
  joinEmpty.hidden = pdfs.length > 0;
  pdfs.forEach((item, index) => {
    const row = document.createElement("li");
    row.className = "file-row image-row";
    const position = document.createElement("div");
    position.className = "position";
    position.textContent = index + 1;
    const filename = document.createElement("div");
    filename.className = "filename";
    const name = document.createElement("strong");
    name.textContent = item.file.name;
    const meta = document.createElement("span");
    meta.textContent = `PDF, ${formatBytes(item.file.size)}`;
    filename.append(name, meta);
    const actions = document.createElement("div");
    actions.className = "row-actions";
    const up = document.createElement("button");
    up.type = "button";
    up.className = "icon-button";
    up.textContent = "↑";
    up.disabled = index === 0;
    up.addEventListener("click", () => movePdf(index, index - 1));
    const down = document.createElement("button");
    down.type = "button";
    down.className = "icon-button";
    down.textContent = "↓";
    down.disabled = index === pdfs.length - 1;
    down.addEventListener("click", () => movePdf(index, index + 1));
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "icon-button danger-button";
    remove.textContent = "×";
    remove.addEventListener("click", () => removePdf(index));
    actions.append(up, down, remove);
    row.append(position, filename, actions);
    joinList.append(row);
  });
  updateJoinSummary();
}

function setPdfs(files) {
  pdfs = Array.from(files)
    .filter((file) => file.name.toLowerCase().endsWith(".pdf"))
    .map((file) => ({ file }));
  syncJoinInput();
  renderPdfs();
}

joinInput.addEventListener("change", () => setPdfs(joinInput.files));

renderPdfs();
