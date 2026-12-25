(() => {
  try {
    let theme = localStorage.getItem("docos:theme");
    if (!theme && window.matchMedia?.("(prefers-color-scheme: dark)").matches) theme = "dark";
    if (theme === "dark" || theme === "light") document.documentElement.dataset.theme = theme;
  } catch {
    // Theme preference is optional when browser storage is unavailable.
  }
})();
