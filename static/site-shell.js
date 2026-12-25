(() => {
  const sourceUrl = document.currentScript?.dataset.sourceUrl;
  const proPage = document.currentScript?.dataset.pro === "1";
  const batchListed = document.currentScript?.dataset.batch === "1";
  const recentKey = "docos:recent-tools";
  const shortcut = /Mac|iPhone|iPad/.test(navigator.platform || "") ? "⌘K" : "Ctrl K";
  const maxRecent = 6;
  const popularSlugs = ["/compress-pdf", "/merge-pdf", "/sign-pdf", "/redact-pdf", "/pdf-converter", "/images-to-pdf"];
  const state = { tools: [], visible: [], activeIndex: 0 };

  const readRecent = () => {
    try {
      const saved = JSON.parse(localStorage.getItem(recentKey) || "[]");
      return Array.isArray(saved) ? saved.filter((item) => typeof item === "string").slice(0, maxRecent) : [];
    } catch (_error) {
      return [];
    }
  };

  const rememberTool = (slug) => {
    if (!slug) return;
    const next = [slug, ...readRecent().filter((item) => item !== slug)].slice(0, maxRecent);
    try {
      localStorage.setItem(recentKey, JSON.stringify(next));
    } catch (_error) {
      // Recent tools are optional when browser storage is unavailable.
    }
  };

  const installFooter = () => {
    const shell = document.querySelector("main.shell");
    if (!shell || shell.querySelector(".site-footer")) return;
    const footer = document.createElement("footer");
    footer.className = "site-footer";
    footer.innerHTML = `
      <svg class="footer-umbrella" viewBox="0 0 40 96" aria-hidden="true" focusable="false"><path d="M20 30V14c0-9-13-9-13 0v3"/><path class="canopy" d="M20 26c5 8 8 24 6 48l-6 12-6-12c-2-24 1-40 6-48z"/><path d="M20 86v6M14.5 62h11"/></svg>
      <div class="site-footer-brand">
        <img src="/static/docos-mark.svg" alt="" width="28" height="28">
        <span><strong>DocOS</strong></span>
      </div>
      <nav aria-label="Footer navigation">
        <a href="/">Tools</a>
        ${batchListed ? '<a href="/batch">Batch</a>' : ""}
        ${proPage ? '<a href="/pro">DocOS Pro</a>' : ""}
        <a href="/privacy">Privacy</a>
        <a href="/terms">Terms</a>
        <a href="/contact">Contact</a>
      </nav>
      <p>Request-only processing. No persistent document storage.</p>
    `;
    if (sourceUrl) {
      const license = document.createElement("p");
      const link = document.createElement("a");
      link.href = sourceUrl;
      link.textContent = "Get the source code";
      license.append("Free software under the GNU AGPL, version 3. ", link);
      footer.appendChild(license);
    }
    shell.appendChild(footer);
  };

  const installPalette = () => {
    if (document.querySelector("[data-command-palette]")) return document.querySelector("[data-command-palette]");
    const dialog = document.createElement("dialog");
    dialog.className = "command-palette";
    dialog.dataset.commandPalette = "true";
    dialog.innerHTML = `
      <div class="command-surface">
        <div class="command-search-row">
          <img src="/static/docos-mark.svg" alt="" width="36" height="36">
          <label>
            <span class="sr-only">Search DocOS tools</span>
            <input type="search" placeholder="Search tools and actions" autocomplete="off" data-command-search>
          </label>
          <button class="command-close" type="button" aria-label="Close tool search">×</button>
        </div>
        <div class="command-heading">
          <span data-command-label>Recent tools</span>
          <small data-command-count></small>
        </div>
        <div class="command-results" role="listbox" aria-label="DocOS tools" data-command-results></div>
        <div class="command-footer"><span><kbd>↑</kbd><kbd>↓</kbd> Navigate</span><span><kbd>↵</kbd> Open</span><span><kbd>Esc</kbd> Close</span></div>
      </div>
    `;
    document.body.appendChild(dialog);
    return dialog;
  };

  const dialog = installPalette();
  const search = dialog.querySelector("[data-command-search]");
  const results = dialog.querySelector("[data-command-results]");
  const label = dialog.querySelector("[data-command-label]");
  const count = dialog.querySelector("[data-command-count]");

  const setActive = (index) => {
    if (!state.visible.length) return;
    state.activeIndex = (index + state.visible.length) % state.visible.length;
    results.querySelectorAll(".command-result").forEach((item, itemIndex) => {
      const active = itemIndex === state.activeIndex;
      item.classList.toggle("is-active", active);
      item.setAttribute("aria-selected", String(active));
      if (active) item.scrollIntoView({ block: "nearest" });
    });
  };

  const renderResults = () => {
    const query = (search.value || "").toLowerCase().trim();
    const recent = readRecent();
    const recentTools = recent.map((slug) => state.tools.find((tool) => tool.slug === slug)).filter(Boolean);
    const popularTools = popularSlugs.map((slug) => state.tools.find((tool) => tool.slug === slug)).filter(Boolean);
    const suggestedTools = [...recentTools, ...popularTools.filter((tool) => !recent.includes(tool.slug))].slice(0, 8);
    state.visible = query
      ? state.tools.filter((tool) => `${tool.name} ${tool.label || ""} ${tool.keywords || ""} ${tool.category} ${tool.description}`.toLowerCase().includes(query))
      : suggestedTools;
    state.activeIndex = 0;
    results.replaceChildren();
    label.textContent = query ? "Matching tools" : recentTools.length ? "Recent and suggested" : "Suggested tools";
    count.textContent = `${state.visible.length} ${state.visible.length === 1 ? "result" : "results"}`;

    if (!state.visible.length) {
      const empty = document.createElement("p");
      empty.className = "command-empty";
      empty.textContent = "No matching tool. Try a task like merge, sign, or convert.";
      results.appendChild(empty);
      return;
    }

    state.visible.forEach((tool, index) => {
      const item = document.createElement("a");
      item.className = "command-result";
      item.href = tool.slug;
      item.setAttribute("role", "option");
      item.setAttribute("aria-selected", String(index === 0));
      item.innerHTML = '<span class="command-result-copy"><strong></strong><small></small></span><span class="command-result-category"></span>';
      item.querySelector("strong").textContent = tool.label || tool.name;
      item.querySelector("small").textContent = tool.description;
      item.querySelector(".command-result-category").textContent = tool.pro_required ? "Pro" : tool.category;
      item.addEventListener("mouseenter", () => setActive(index));
      item.addEventListener("click", () => rememberTool(tool.slug));
      results.appendChild(item);
    });
  };

  const openPalette = () => {
    renderResults();
    if (typeof dialog.showModal === "function") dialog.showModal();
    else dialog.setAttribute("open", "open");
    search.focus();
    search.select();
  };

  const closePalette = () => {
    if (typeof dialog.close === "function") dialog.close();
    else dialog.removeAttribute("open");
  };

  installFooter();
  document.querySelectorAll(".command-open").forEach((button) => {
    button.title = `Search all tools (${shortcut})`;
    button.addEventListener("click", openPalette);
  });
  dialog.querySelector(".command-close").addEventListener("click", closePalette);
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) closePalette();
  });
  search.addEventListener("input", renderResults);
  search.addEventListener("keydown", (event) => {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActive(state.activeIndex + 1);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive(state.activeIndex - 1);
    } else if (event.key === "Enter" && state.visible.length) {
      event.preventDefault();
      const selected = results.querySelector('.command-result[aria-selected="true"]');
      selected?.click();
    }
  });
  document.addEventListener("keydown", (event) => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
      event.preventDefault();
      openPalette();
    }
  });

  fetch("/api/tools", { headers: { Accept: "application/json" } })
    .then((response) => {
      if (!response.ok) throw new Error("Tool navigation is unavailable.");
      return response.json();
    })
    .then((payload) => {
      state.tools = Array.isArray(payload.tools) ? payload.tools : [];
      const currentPath = window.location.pathname;
      const current = state.tools.find((tool) => tool.slug === currentPath || tool.aliases?.includes(currentPath));
      if (current && !["/pro", "/setup"].includes(current.slug)) rememberTool(current.slug);
      window.DocOSTools = state.tools;
      document.dispatchEvent(new CustomEvent("docos:tools-ready", { detail: { tools: state.tools } }));
      if (dialog.open) renderResults();
    })
    .catch(() => {
      count.textContent = "Navigation unavailable";
    });
})();
