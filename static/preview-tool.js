const previewUrlMap = new WeakMap();

function revokePreviewUrl(input) {
  const previousUrl = previewUrlMap.get(input);
  if (previousUrl) URL.revokeObjectURL(previousUrl);
  previewUrlMap.delete(input);
}

function fileKind(file) {
  if (!file) return null;
  if (file.type.startsWith("image/")) return "image";
  if (file.type === "application/pdf" || file.name.toLowerCase().endsWith(".pdf")) return "pdf";
  return null;
}

function formatPreviewBytes(bytes) {
  if (!bytes) return "0 KB";
  const units = ["B", "KB", "MB", "GB"];
  const exponent = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const value = bytes / 1024 ** exponent;
  return `${value >= 10 || exponent === 0 ? value.toFixed(0) : value.toFixed(1)} ${units[exponent]}`;
}

function ensurePreviewPanel(input) {
  let panel = input.closest("form")?.querySelector(`[data-preview-for="${input.name || input.id}"]`);
  if (panel) return panel;

  const slot = input.closest(".picker") && input.form?.querySelector("[data-file-preview]");
  const anchor = slot || input.closest(".dropzone") || input.closest(".field") || input;
  panel = document.createElement("div");
  panel.className = "file-preview";
  panel.dataset.previewFor = input.name || input.id;
  panel.hidden = true;
  anchor.insertAdjacentElement("afterend", panel);
  return panel;
}

function renderPreview(input) {
  const panel = ensurePreviewPanel(input);
  revokePreviewUrl(input);

  const file = input.files?.[0];
  const kind = fileKind(file);
  if (!file || !kind) {
    panel.hidden = true;
    panel.replaceChildren();
    return;
  }

  const url = URL.createObjectURL(file);
  previewUrlMap.set(input, url);

  const header = document.createElement("div");
  header.className = "file-preview-header";
  const title = document.createElement("strong");
  title.textContent = file.name;
  const meta = document.createElement("span");
  meta.className = "file-preview-meta";
  meta.textContent = `${kind.toUpperCase()}, ${formatPreviewBytes(file.size)}`;
  const action = document.createElement("a");
  action.href = url;
  action.target = "_blank";
  action.rel = "noopener noreferrer";
  action.textContent = "Open preview";
  const titleGroup = document.createElement("div");
  titleGroup.append(title, meta);
  header.append(titleGroup, action);

  const body = document.createElement("div");
  body.className = "file-preview-body";
  if (kind === "image") {
    const image = document.createElement("img");
    image.alt = `Preview of ${file.name}`;
    image.src = url;
    body.append(image);
  } else if (!input.form?.querySelector("[data-page-grid]")) {
    // Tools with a page grid already show every page.
    const frame = document.createElement("iframe");
    frame.title = `Preview of ${file.name}`;
    frame.src = `${url}#view=FitH`;
    body.append(frame);
    const fallback = document.createElement("span");
    fallback.className = "file-preview-note";
    fallback.textContent = "If the embedded preview does not load, open the preview in a new tab.";
    body.append(fallback);
  }

  if (input.files.length > 1) {
    const note = document.createElement("span");
    note.className = "file-preview-note";
    note.textContent = `Showing the first of ${input.files.length} selected files.`;
    body.append(note);
  }

  panel.replaceChildren(header, ...(body.childElementCount ? [body] : []));
  panel.hidden = false;
}

document.querySelectorAll('input[type="file"]').forEach((input) => {
  input.addEventListener("change", () => renderPreview(input));
});

window.DocOSPreview = {
  render: renderPreview,
};

window.addEventListener("pagehide", () => {
  document.querySelectorAll('input[type="file"]').forEach(revokePreviewUrl);
});
