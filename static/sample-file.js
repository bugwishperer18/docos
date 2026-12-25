(function () {
  function canUseSample(input) {
    const form = input.closest("form");
    if (!form || input.dataset.sampleBound === "true") return false;
    const action = form.getAttribute("action") || window.location.pathname;
    if (input.name !== "pdf" || input.multiple || action.includes("unlock")) return false;
    return input.accept.includes("pdf") || input.accept.includes(".pdf");
  }

  function sampleUrlFor(form) {
    const action = form.getAttribute("action") || window.location.pathname;
    if (action.includes("forms") || action.includes("fill-pdf")) return "/samples/form.pdf";
    return "/samples/basic.pdf";
  }

  async function loadSample(input, button) {
    const form = input.closest("form");
    const original = button.textContent;
    button.disabled = true;
    button.textContent = "Loading sample...";
    try {
      const response = await fetch(sampleUrlFor(form));
      if (!response.ok) throw new Error("Sample PDF could not be loaded.");
      const blob = await response.blob();
      const filename = sampleUrlFor(form).endsWith("form.pdf") ? "DocOS form sample.pdf" : "DocOS sample.pdf";
      const file = new File([blob], filename, { type: "application/pdf" });
      const transfer = new DataTransfer();
      transfer.items.add(file);
      input.files = transfer.files;
      input.dispatchEvent(new Event("change", { bubbles: true }));
    } catch (error) {
      button.textContent = error.message || "Sample unavailable";
      window.setTimeout(() => {
        button.textContent = original;
        button.disabled = false;
      }, 2200);
      return;
    }
    button.textContent = "Sample loaded";
    window.setTimeout(() => {
      button.textContent = original;
      button.disabled = false;
    }, 1600);
  }

  document.querySelectorAll('input[type="file"]').forEach((input) => {
    if (!canUseSample(input)) return;
    input.dataset.sampleBound = "true";
    const button = document.createElement("button");
    button.className = input.closest(".picker") ? "sample-button" : "secondary sample-button";
    button.type = "button";
    button.textContent = "Try sample PDF";
    button.addEventListener("click", () => loadSample(input, button));
    input.closest(".dropzone")?.insertAdjacentElement("afterend", button);
  });
})();
