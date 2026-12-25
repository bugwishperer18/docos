(() => {
  const storageKey = "docos:theme";
  const root = document.documentElement;
  const media = window.matchMedia?.("(prefers-color-scheme: dark)");

  const preferredTheme = () => {
    const saved = localStorage.getItem(storageKey);
    if (saved === "dark" || saved === "light") return saved;
    return media?.matches ? "dark" : "light";
  };

  const applyTheme = (theme) => {
    root.dataset.theme = theme;
    root.style.colorScheme = theme;
    document.querySelectorAll("[data-docos-theme-color]").forEach((meta) => {
      meta.setAttribute("content", theme === "dark" ? "#111a2e" : "#ffffff");
    });
    document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
      const dark = theme === "dark";
      button.setAttribute("aria-pressed", String(dark));
      button.setAttribute("title", dark ? "Use light theme" : "Use dark theme");
    });
  };

  const installToggle = () => {
    const topbar = document.querySelector(".topbar");
    if (!topbar || topbar.querySelector("[data-theme-toggle]")) return;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "theme-toggle";
    button.dataset.themeToggle = "true";
    button.setAttribute("aria-label", "Toggle dark mode");
    button.innerHTML = '<svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="8"/><path class="half" d="M12 4a8 8 0 0 1 0 16z"/></svg>';
    button.addEventListener("click", () => {
      const next = root.dataset.theme === "dark" ? "light" : "dark";
      localStorage.setItem(storageKey, next);
      applyTheme(next);
    });
    (topbar.querySelector(".site-nav") || topbar).appendChild(button);
    applyTheme(preferredTheme());
  };

  applyTheme(preferredTheme());
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", installToggle, { once: true });
  } else {
    installToggle();
  }

  media?.addEventListener?.("change", () => {
    if (!localStorage.getItem(storageKey)) applyTheme(preferredTheme());
  });
})();
