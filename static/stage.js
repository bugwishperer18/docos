/*
 * The blue panel on a tool page: dropping a file, small previews of the settings on the drawn sheet,
 * and showing the password box when a file needs it.
 */
(() => {
  document.querySelectorAll(".tool").forEach((form) => {
    const stage = form.querySelector(".stage");
    const input = stage?.querySelector('.picker input[type="file"]');
    if (!stage || !input) return;

    // Dropping a file beside the panel would make the browser leave the page, so the whole form accepts it.
    let depth = 0;
    const carriesFiles = (event) => Array.from(event.dataTransfer?.types || []).includes("Files");
    form.addEventListener("dragenter", (event) => {
      if (!carriesFiles(event)) return;
      event.preventDefault();
      depth += 1;
      stage.classList.add("is-dragging");
    });
    form.addEventListener("dragover", (event) => {
      if (carriesFiles(event)) event.preventDefault();
    });
    form.addEventListener("dragleave", (event) => {
      if (!carriesFiles(event)) return;
      depth = Math.max(0, depth - 1);
      if (!depth) stage.classList.remove("is-dragging");
    });
    form.addEventListener("drop", (event) => {
      if (!carriesFiles(event)) return;
      event.preventDefault();
      depth = 0;
      stage.classList.remove("is-dragging");
      const transfer = new DataTransfer();
      Array.from(event.dataTransfer.files).slice(0, input.multiple ? undefined : 1).forEach((file) => transfer.items.add(file));
      input.files = transfer.files;
      input.dispatchEvent(new Event("change", { bubbles: true }));
    });

    // Until there is a file, the main button asks for one and opens the picker.
    const submit = form.querySelector('.settings > button[type="submit"]');
    const action = submit.textContent;
    const pick = stage.querySelector(".pick").textContent;
    const showChosen = () => {
      const chosen = input.files.length > 0;
      if (form.classList.contains("has-file") === chosen && submit.dataset.ready) return;
      submit.dataset.ready = "true";
      form.classList.toggle("has-file", chosen);
      submit.textContent = chosen ? action : `${pick} first`;
    };
    submit.addEventListener("click", (event) => {
      if (input.files.length) return;
      event.preventDefault();
      input.click();
    });
    input.addEventListener("change", () => {
      const first = !form.classList.contains("has-file");
      showChosen();
      if (first && input.files.length && stage.getBoundingClientRect().top < 0) stage.scrollIntoView({ block: "start" });
    });
    // Lists can remove the last file without a change event.
    form.addEventListener("click", () => window.setTimeout(showChosen));
    showChosen();

    const passwordBox = form.querySelector("[data-password-box]");
    const note = form.querySelector(".status-note");
    if (passwordBox && note) {
      new MutationObserver(() => {
        if (note.classList.contains("is-error") && /password/i.test(note.textContent)) passwordBox.open = true;
      }).observe(note, { attributes: true, childList: true });
    }

    previewSettings(form, stage.querySelector(".sheet"));
  });

  // The sheet follows the settings that can be seen on a page.
  function previewSettings(form, sheet) {
    if (!sheet) return;
    const value = (name) => form.elements[name]?.value ?? "";
    const text = (selector, words) => sheet.querySelectorAll(selector).forEach((node) => { node.textContent = words; });
    const scenes = {
      compress: () => sheet.style.setProperty("--shrink", { standard: 0.8, balanced: 0.66, small: 0.54, smallest: 0.42 }[value("mode")] || 0.66),
      rotate: () => sheet.style.setProperty("--turn", `${{ 90: 90, 180: 180, 270: -90 }[value("degrees")] || 90}deg`),
      number: () => {
        const total = form.elements.include_total?.checked ? ` of ${Number(value("start_number") || 1) + 9}` : "";
        text(".notice-number", `${value("prefix")}${value("start_number") || 1}${total}${value("suffix")}`.slice(0, 26));
        sheet.dataset.place = value("placement");
      },
      stamp: () => {
        if (value("stamp_type") === "text") text(".rubber-stamp", value("stamp_text").slice(0, 16) || "Copy");
      },
      metadata: () => text(".tag", `Author: ${value("author").slice(0, 14) || "Maya"}`),
    };
    const draw = scenes[form.dataset.scene];
    if (!draw) return;
    form.addEventListener("input", draw);
    form.addEventListener("change", draw);
    draw();
  }
})();
