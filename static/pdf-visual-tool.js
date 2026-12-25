(function () {
  const forms = Array.from(document.querySelectorAll("[data-visual-tool]"));
  const state = new WeakMap();
  const BLANK_PAGE = "data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==";

  function rangeFromNumbers(numbers) {
    const sorted = Array.from(new Set(numbers)).sort((a, b) => a - b);
    const ranges = [];
    let start = null;
    let previous = null;
    sorted.forEach((number) => {
      if (start === null) {
        start = number;
        previous = number;
      } else if (number === previous + 1) {
        previous = number;
      } else {
        ranges.push(start === previous ? `${start}` : `${start}-${previous}`);
        start = number;
        previous = number;
      }
    });
    if (start !== null) ranges.push(start === previous ? `${start}` : `${start}-${previous}`);
    return ranges.join(", ");
  }

  function input(form, name) {
    return form.querySelector(`[name="${name}"]`);
  }

  function setValue(form, name, value) {
    const field = input(form, name);
    if (field) field.value = value;
  }

  function status(node, title, detail, tone = "") {
    if (!node) return;
    node.className = `status-note ${tone ? `is-${tone}` : ""}`.trim();
    const heading = document.createElement("strong");
    heading.textContent = title;
    const text = document.createElement("span");
    text.textContent = detail;
    node.replaceChildren(heading, text);
  }

  /** Draw a page when it comes into view. Only tools that run in the browser need this. */
  function drawWhenVisible(form, card, page) {
    const { document: source } = state.get(form);
    if (page.image || !source) return;
    const observer = new IntersectionObserver(async ([entry]) => {
      if (!entry.isIntersecting) return;
      observer.disconnect();
      if (!page.drawing) page.drawing = source.image(page.page);
      try {
        page.image = await page.drawing;
        card.querySelector("img").src = page.image;
      } catch (_error) {
        // The page number stays usable without its picture.
      }
    }, { rootMargin: "300px" });
    observer.observe(card);
  }

  function renderPageGrid(form) {
    const data = state.get(form);
    const grid = form.querySelector("[data-page-grid]");
    if (!grid || !data?.pages?.length) return;
    grid.replaceChildren();
    const isOrganize = data.tool === "organize";
    const pages = isOrganize ? data.order.map((number) => data.pages[number - 1]) : data.pages;
    pages.forEach((page, position) => {
      const image = page.image || BLANK_PAGE;
      const card = document.createElement(isOrganize ? "article" : "button");
      if (!isOrganize) card.type = "button";
      card.className = "page-thumb";
      card.dataset.page = page.page;
      card.draggable = isOrganize;
      card.innerHTML = isOrganize
        ? `<img alt="Page ${page.page}" src="${image}"><span>Page ${page.page}</span><span class="thumb-actions"><button type="button" data-page-action="earlier" aria-label="Move page ${page.page} earlier" title="Move earlier" ${position === 0 ? "disabled" : ""}>←</button><button type="button" data-page-action="later" aria-label="Move page ${page.page} later" title="Move later" ${position === pages.length - 1 ? "disabled" : ""}>→</button><button type="button" data-page-action="rotate" aria-label="Rotate page ${page.page}">Rotate</button><button type="button" data-page-action="delete" aria-label="${data.deleted.has(page.page) ? "Keep" : "Delete"} page ${page.page}">${data.deleted.has(page.page) ? "Keep" : "Delete"}</button></span>`
        : `<img alt="Page ${page.page}" src="${image}"><span>Page ${page.page}</span>`;
      if (data.selected.has(page.page)) card.classList.add("is-selected");
      if (data.deleted.has(page.page)) card.classList.add("is-deleted");
      if (data.rotations[page.page]) card.dataset.rotation = data.rotations[page.page];
      if (!isOrganize) card.addEventListener("click", () => handlePageClick(form, page.page));
      card.addEventListener("dragstart", (event) => event.dataTransfer.setData("text/plain", String(page.page)));
      card.addEventListener("dragover", (event) => event.preventDefault());
      card.addEventListener("drop", (event) => {
        event.preventDefault();
        const from = Number(event.dataTransfer.getData("text/plain"));
        moveOrganizePage(form, from, page.page);
      });
      [["earlier", -1], ["later", 1]].forEach(([action, step]) => {
        card.querySelector(`[data-page-action="${action}"]`)?.addEventListener("click", () => {
          moveOrganizePage(form, page.page, data.order[data.order.indexOf(page.page) + step]);
          keepFocus(form, page.page, action);
        });
      });
      card.querySelector('[data-page-action="rotate"]')?.addEventListener("click", () => {
        rotateOrganizePage(form, page.page);
        keepFocus(form, page.page, "rotate");
      });
      card.querySelector('[data-page-action="delete"]')?.addEventListener("click", () => {
        toggleOrganizeDelete(form, page.page);
        keepFocus(form, page.page, "delete");
      });
      grid.append(card);
      drawWhenVisible(form, card, page);
    });
  }

  /** The grid is rebuilt after each change, so return keyboard focus to the button that was used. */
  function keepFocus(form, pageNumber, action) {
    const card = form.querySelector(`[data-page-grid] [data-page="${pageNumber}"]`);
    const button = card?.querySelector(`[data-page-action="${action}"]`);
    (button?.disabled ? card.querySelector("button:not(:disabled)") : button)?.focus();
  }

  function syncFields(form) {
    const data = state.get(form);
    if (!data) return;
    const pages = data.pages.map((page) => page.page);
    if (data.tool === "rotate") {
      setValue(form, "pages", data.selected.size === pages.length ? "all" : rangeFromNumbers(data.selected));
    }
    if (data.tool === "split") {
      const range = rangeFromNumbers(data.selected);
      setValue(form, "ranges", range || "1");
    }
    if (data.tool === "organize") {
      setValue(form, "page_order", data.order.join(", "));
      setValue(form, "remove_pages", rangeFromNumbers(data.deleted));
      setValue(form, "rotate_right", rangeFromNumbers(Object.entries(data.rotations).filter(([, v]) => v === 90).map(([k]) => Number(k))));
      setValue(form, "rotate_left", rangeFromNumbers(Object.entries(data.rotations).filter(([, v]) => v === 270 || v === -90).map(([k]) => Number(k))));
      setValue(form, "rotate_180", rangeFromNumbers(Object.entries(data.rotations).filter(([, v]) => v === 180).map(([k]) => Number(k))));
    }
  }

  function handlePageClick(form, pageNumber) {
    const data = state.get(form);
    if (!data) return;
    if (data.tool === "rotate" || data.tool === "split") {
      if (data.selected.has(pageNumber)) data.selected.delete(pageNumber);
      else data.selected.add(pageNumber);
      if (data.selected.size === 0) data.selected.add(pageNumber);
    }
    syncFields(form);
    renderPageGrid(form);
  }

  function rotateOrganizePage(form, pageNumber) {
    const data = state.get(form);
    if (!data) return;
    const current = data.rotations[pageNumber] || 0;
    const next = current === 0 ? 90 : current === 90 ? 180 : current === 180 ? 270 : 0;
    if (next === 0) delete data.rotations[pageNumber];
    else data.rotations[pageNumber] = next;
    syncFields(form);
    renderPageGrid(form);
  }

  function toggleOrganizeDelete(form, pageNumber) {
    const data = state.get(form);
    if (!data) return;
    if (data.deleted.has(pageNumber)) data.deleted.delete(pageNumber);
    else data.deleted.add(pageNumber);
    syncFields(form);
    renderPageGrid(form);
  }

  function moveOrganizePage(form, fromPage, toPage) {
    const data = state.get(form);
    if (!data || fromPage === toPage) return;
    const fromIndex = data.order.indexOf(fromPage);
    const toIndex = data.order.indexOf(toPage);
    if (fromIndex === -1 || toIndex === -1) return;
    const [page] = data.order.splice(fromIndex, 1);
    data.order.splice(toIndex, 0, page);
    syncFields(form);
    renderPageGrid(form);
  }

  function bindControls(form) {
    form.querySelector("[data-select-all-pages]")?.addEventListener("click", () => {
      const data = state.get(form);
      data.selected = new Set(data.pages.map((page) => page.page));
      syncFields(form);
      renderPageGrid(form);
    });
    form.querySelector("[data-clear-pages]")?.addEventListener("click", () => {
      const data = state.get(form);
      data.selected = new Set([1]);
      syncFields(form);
      renderPageGrid(form);
    });
  }

  function bindCrop(form) {
    const area = form.querySelector("[data-crop-canvas]");
    if (!area) return;
    let draft = null;
    area.addEventListener("pointerdown", (event) => {
      if (!state.get(form)?.pages?.length) return;
      area.setPointerCapture(event.pointerId);
      draft = { id: event.pointerId, x: event.clientX, y: event.clientY };
    });
    area.addEventListener("pointerup", (event) => {
      if (!draft || draft.id !== event.pointerId) return;
      const page = state.get(form).pages[0];
      const rect = area.getBoundingClientRect();
      const left = Math.min(draft.x, event.clientX) - rect.left;
      const top = Math.min(draft.y, event.clientY) - rect.top;
      const right = rect.right - Math.max(draft.x, event.clientX);
      const bottom = rect.bottom - Math.max(draft.y, event.clientY);
      setValue(form, "margin", "0");
      setValue(form, "left_margin", Math.max(0, Math.round((left / rect.width) * page.width)));
      setValue(form, "right_margin", Math.max(0, Math.round((right / rect.width) * page.width)));
      setValue(form, "top_margin", Math.max(0, Math.round((top / rect.height) * page.height)));
      setValue(form, "bottom_margin", Math.max(0, Math.round((bottom / rect.height) * page.height)));
      draft = null;
      status(form.querySelector("[data-visual-status]"), "Crop margins updated", "The side margin fields now match the rectangle you drew.", "success");
    });
  }

  function bindOverlay(form) {
    const area = form.querySelector("[data-overlay-canvas]");
    if (!area) return;
    area.addEventListener("click", (event) => {
      const data = state.get(form);
      if (!data?.pages?.length) return;
      const rect = area.getBoundingClientRect();
      const x = ((event.clientX - rect.left) / rect.width) * 100;
      const y = ((event.clientY - rect.top) / rect.height) * 100;
      setValue(form, "x_pct", x.toFixed(2));
      setValue(form, "y_pct", y.toFixed(2));
      setValue(form, "page_number", data.pages[0].page);
      status(form.querySelector("[data-visual-status]"), "Overlay position set", "The signature or stamp will use this exact page position.", "success");
    });
  }

  async function loadPreview(form) {
    const fileInput = form.querySelector('input[type="file"][name="pdf"]');
    const file = fileInput?.files?.[0];
    const statusNode = form.querySelector("[data-visual-status]");
    const data = state.get(form);
    if (!file || !data) return;
    status(statusNode, "Rendering page previews", "Preparing visual controls from the selected PDF.");
    try {
      const pages = form.dataset.localTool ? await openInBrowser(form, file) : await renderOnHost(form, file);
      if (!pages) return;
      data.pages = pages;
      data.selected = new Set(data.pages.map((page) => page.page));
      data.order = data.pages.map((page) => page.page);
      data.deleted = new Set();
      data.rotations = {};
      renderPageGrid(form);
      renderSpecialCanvas(form);
      syncFields(form);
      status(statusNode, "Preview ready", "Use the pages below, or type in the settings.", "success");
    } catch (error) {
      status(statusNode, "Preview unavailable", error.message, "error");
    }
  }

  async function openInBrowser(form, file) {
    const data = state.get(form);
    const attempt = (data.attempt = (data.attempt || 0) + 1);
    data.document?.close();
    data.document = null;
    data.pages = [];
    form.querySelector("[data-page-grid]")?.replaceChildren();
    let opened;
    try {
      opened = await window.DocOSLocalPreview.open(file, input(form, "password")?.value);
    } catch (error) {
      if (attempt !== data.attempt) return null;
      throw error;
    }
    if (attempt !== data.attempt) {
      opened.close();
      return null;
    }
    data.document = opened;
    return Array.from({ length: opened.count }, (_, index) => ({ page: index + 1, image: "" }));
  }

  async function renderOnHost(form, file) {
    const payload = new FormData();
    payload.append("pdf", file);
    payload.append("scale", "0.9");
    const password = input(form, "password")?.value;
    if (password) payload.append("password", password);
    const response = await fetch("/pdf/preview-pages", { method: "POST", body: payload });
    const result = await response.json();
    if (!response.ok || !result.ok) throw new Error(result.error || "Preview failed.");
    return result.pages || [];
  }

  function renderSpecialCanvas(form) {
    const data = state.get(form);
    const page = data?.pages?.[0];
    ["[data-crop-canvas]", "[data-overlay-canvas]"].forEach((selector) => {
      const area = form.querySelector(selector);
      if (!area || !page) return;
      area.innerHTML = `<img alt="Page ${page.page} preview" src="${page.image}">`;
    });
  }

  forms.forEach((form) => {
    state.set(form, { tool: form.dataset.visualTool, pages: [], selected: new Set(), order: [], deleted: new Set(), rotations: {} });
    bindControls(form);
    bindCrop(form);
    bindOverlay(form);
    const fileInput = form.querySelector('input[type="file"][name="pdf"]');
    fileInput?.addEventListener("change", () => loadPreview(form));
    input(form, "password")?.addEventListener("change", () => loadPreview(form));
  });
})();
