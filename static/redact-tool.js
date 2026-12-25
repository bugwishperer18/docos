const redactInput = document.querySelector("#redact-pdf-input");
const redactPassword = redactInput?.form?.querySelector('[name="password"]');
const redactPreview = document.querySelector("#redact-preview");
const redactStatus = document.querySelector("#redact-status");
const redactJson = document.querySelector("#redact-json");
const redactCount = document.querySelector("#redact-count");
const redactSubmit = document.querySelector("#redact-submit");

let redactPages = [];
let redactBoxes = [];
let activeDraft = null;
let nextBoxId = 1;

function setRedactStatus(title, detail, tone = "") {
  if (!redactStatus) return;
  const toneClass = tone ? `is-${tone}` : "";
  redactStatus.className = `status-note ${toneClass}`.trim();
  redactStatus.innerHTML = `<strong>${title}</strong><span>${detail}</span>`;
}

function boxLabel(count) {
  if (!count) return "No boxes";
  return `${count} ${count === 1 ? "box" : "boxes"}`;
}

function syncRedactions() {
  const sorted = redactBoxes
    .map((box) => ({
      page: box.page,
      x: Number(box.x.toFixed(2)),
      y: Number(box.y.toFixed(2)),
      width: Number(box.width.toFixed(2)),
      height: Number(box.height.toFixed(2)),
    }))
    .sort((a, b) => a.page - b.page || a.y - b.y || a.x - b.x);
  if (redactJson) redactJson.value = sorted.length ? JSON.stringify(sorted, null, 2) : "";
  if (redactCount) redactCount.textContent = boxLabel(sorted.length);
  if (redactSubmit) redactSubmit.disabled = sorted.length === 0;
}

function renderBoxes(pageElement, pageNumber) {
  pageElement.querySelectorAll(".redact-box").forEach((node) => node.remove());
  redactBoxes
    .filter((box) => box.page === pageNumber)
    .forEach((box, index) => {
      const boxElement = document.createElement("button");
      boxElement.type = "button";
      boxElement.className = "redact-box";
      boxElement.style.left = `${box.x}%`;
      boxElement.style.top = `${box.y}%`;
      boxElement.style.width = `${box.width}%`;
      boxElement.style.height = `${box.height}%`;
      boxElement.title = "Remove redaction box";
      boxElement.setAttribute("aria-label", `Remove redaction box ${index + 1} on page ${pageNumber}`);
      boxElement.addEventListener("click", (event) => {
        event.stopPropagation();
        redactBoxes = redactBoxes.filter((item) => item.id !== box.id);
        renderAllBoxes();
        syncRedactions();
      });
      pageElement.append(boxElement);
    });
}

function renderAllBoxes() {
  document.querySelectorAll("[data-redact-page]").forEach((pageElement) => {
    renderBoxes(pageElement, Number(pageElement.dataset.redactPage));
  });
}

function percentBox(pageElement, startX, startY, currentX, currentY) {
  const rect = pageElement.getBoundingClientRect();
  // A drag can end outside the page. Keep both edges on it, rounded outward so the box never shrinks.
  const span = (from, to, origin, size) => {
    const percent = (point) => Math.max(0, Math.min(100, ((point - origin) / size) * 100));
    const start = Math.floor(percent(Math.min(from, to)) * 100);
    const end = Math.ceil(percent(Math.max(from, to)) * 100);
    return [start / 100, (end - start) / 100];
  };
  const [x, width] = span(startX, currentX, rect.left, rect.width);
  const [y, height] = span(startY, currentY, rect.top, rect.height);
  return { x, y, width, height };
}

function updateDraft(pageElement, box) {
  let draft = pageElement.querySelector(".redact-draft");
  if (!draft) {
    draft = document.createElement("div");
    draft.className = "redact-draft";
    pageElement.append(draft);
  }
  draft.style.left = `${box.x}%`;
  draft.style.top = `${box.y}%`;
  draft.style.width = `${box.width}%`;
  draft.style.height = `${box.height}%`;
}

function removeDraft(pageElement) {
  pageElement.querySelector(".redact-draft")?.remove();
}

function bindPageDrawing(pageElement) {
  pageElement.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || event.target.classList.contains("redact-box")) return;
    pageElement.setPointerCapture(event.pointerId);
    activeDraft = {
      pageElement,
      page: Number(pageElement.dataset.redactPage),
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
    };
    updateDraft(pageElement, percentBox(pageElement, event.clientX, event.clientY, event.clientX, event.clientY));
  });

  pageElement.addEventListener("pointermove", (event) => {
    if (!activeDraft || activeDraft.pointerId !== event.pointerId || activeDraft.pageElement !== pageElement) return;
    updateDraft(pageElement, percentBox(pageElement, activeDraft.startX, activeDraft.startY, event.clientX, event.clientY));
  });

  pageElement.addEventListener("pointerup", (event) => {
    if (!activeDraft || activeDraft.pointerId !== event.pointerId || activeDraft.pageElement !== pageElement) return;
    const box = percentBox(pageElement, activeDraft.startX, activeDraft.startY, event.clientX, event.clientY);
    removeDraft(pageElement);
    activeDraft = null;
    if (box.width < 0.5 || box.height < 0.5) return;
    redactBoxes.push({ id: nextBoxId++, page: Number(pageElement.dataset.redactPage), ...box });
    renderBoxes(pageElement, Number(pageElement.dataset.redactPage));
    syncRedactions();
  });

  pageElement.addEventListener("pointercancel", () => {
    removeDraft(pageElement);
    activeDraft = null;
  });
}

function renderRedactPages(pages) {
  if (!redactPreview) return;
  redactPreview.replaceChildren();
  pages.forEach((page) => {
    const wrapper = document.createElement("article");
    wrapper.className = "redact-page-card";
    const header = document.createElement("div");
    header.className = "redact-page-header";
    header.innerHTML = `<strong>Page ${page.page}</strong><span>${Math.round(page.width)} x ${Math.round(page.height)} pt</span>`;
    const canvas = document.createElement("div");
    canvas.className = "redact-page-canvas";
    canvas.dataset.redactPage = String(page.page);
    const image = document.createElement("img");
    image.alt = `Page ${page.page} preview`;
    image.src = page.image;
    canvas.append(image);
    bindPageDrawing(canvas);
    wrapper.append(header, canvas);
    redactPreview.append(wrapper);
  });
}

async function loadRedactionPreview() {
  const file = redactInput?.files?.[0];
  redactPages = [];
  redactBoxes = [];
  syncRedactions();
  if (!file) {
    redactPreview?.replaceChildren();
    setRedactStatus("Choose a PDF to begin", "After the preview loads, drag over any sensitive area to create a redaction box.");
    return;
  }

  setRedactStatus("Rendering page previews", "Preparing page images for redaction selection.");
  redactPreview?.replaceChildren();
  const payload = new FormData();
  payload.append("pdf", file);
  payload.append("preview_scale", "1.2");
  if (redactPassword?.value) payload.append("password", redactPassword.value);

  try {
    const response = await fetch("/redact-pdf/preview", { method: "POST", body: payload });
    const result = await response.json();
    if (!response.ok || !result.ok) throw new Error(result.error || "Could not render a preview for this PDF.");
    redactPages = result.pages || [];
    renderRedactPages(redactPages);
    setRedactStatus("Preview ready", "Drag on any page to create a redaction box. Click a box to remove it.", "success");
  } catch (error) {
    setRedactStatus("Preview unavailable", error.message, "error");
  }
}

redactInput?.addEventListener("change", loadRedactionPreview);
redactPassword?.addEventListener("change", loadRedactionPreview);
syncRedactions();
