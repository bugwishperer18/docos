document.querySelectorAll('form[method="post" i]').forEach((form) => {
  if (form.dataset.submitStateBound === "true") return;
  form.dataset.submitStateBound = "true";
  form.addEventListener("submit", (event) => {
    setTimeout(() => {
      if (event.defaultPrevented) return;
      const button = form.querySelector('button[type="submit"]');
      if (!button || button.disabled) return;
      button.dataset.originalLabel = button.textContent;
      button.textContent = button.dataset.processingLabel || "Processing...";
      button.disabled = true;
    }, 0);
  });
  // The browser does not say when a download has finished, so any change to the form makes it ready again.
  const makeReady = () => {
    const button = form.querySelector('button[type="submit"][data-original-label]');
    if (!button) return;
    button.textContent = button.dataset.originalLabel;
    button.disabled = false;
    delete button.dataset.originalLabel;
  };
  form.addEventListener("input", makeReady);
  form.addEventListener("change", makeReady);
  window.addEventListener("pageshow", makeReady);
});
