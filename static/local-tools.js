/*
 * Join, Split, Rotate and Organize run here, in the browser. The form is sent to the DocOS host only if the
 * browser cannot handle the file and the person then chooses to send it.
 */
(function () {
  const forms = Array.from(document.querySelectorAll("form[data-local-tool]"));
  if (!forms.length) return;
  const base = new URL(".", document.currentScript.src);
  const version = new URL(document.currentScript.src).search;
  const FALLBACK_NAMES = { join: "joined.pdf", split: "split.zip", rotate: "rotated.pdf", organize: "organized.pdf" };
  let worker = null;
  let jobs = 0;

  // Start the worker with the page, so the tools keep working if the connection drops.
  function startWorker() {
    worker = new Worker(new URL(`pdf-pages-worker.js${version}`, base));
    return worker;
  }

  function run(tool, files, settings) {
    return new Promise((resolve, reject) => {
      const active = worker || startWorker();
      const id = (jobs += 1);
      const finish = (action, value) => {
        active.removeEventListener("message", onMessage);
        active.removeEventListener("error", onError);
        action(value);
      };
      const onMessage = ({ data }) => {
        if (data.id !== id) return;
        if (data.error) finish(reject, new Error(data.error));
        else finish(resolve, data.bytes);
      };
      const onError = () => {
        active.terminate();
        worker = null;
        finish(reject, new Error("Your browser could not run this tool. Reload the page, or use a newer browser."));
      };
      active.addEventListener("message", onMessage);
      active.addEventListener("error", onError);
      active.postMessage({ id, tool, files, settings });
    });
  }

  function cleanName(value, fallback, extension) {
    const cleaned = (value || "")
      .replace(/\\/g, "/")
      .split("/")
      .pop()
      .replace(/[\u0000-\u001f\u007f:*?"<>|]+/g, "-")
      .replace(/\s+/g, " ")
      .replace(/^[ .]+|[ .]+$/g, "");
    if (!cleaned) return fallback;
    return cleaned.toLowerCase().endsWith(extension) ? cleaned : `${cleaned}${extension}`;
  }

  function save(bytes, filename, type) {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([bytes], { type }));
    link.download = filename;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(link.href), 60000);
  }

  function show(form, message, { failed = false } = {}) {
    let note = form.querySelector("[data-local-result]");
    if (!note) {
      note = document.createElement("div");
      note.dataset.localResult = "true";
      form.querySelector('button[type="submit"]').insertAdjacentElement("afterend", note);
    }
    note.className = failed ? "alert" : "alert local-success";
    note.setAttribute("role", failed ? "alert" : "status");
    note.textContent = message;
    if (!failed) return;
    const offer = document.createElement("p");
    offer.textContent = "You can fix the file or settings and try again. If the file seems fine, DocOS can try it on its host. That uploads the file for this one request.";
    const send = document.createElement("button");
    send.type = "button";
    send.className = "secondary";
    send.textContent = "Upload to the DocOS host";
    send.addEventListener("click", () => {
      form.dataset.sendToHost = "true";
      form.requestSubmit(form.querySelector('button[type="submit"]'));
      delete form.dataset.sendToHost;
    });
    note.append(offer, send);
    note.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  async function handleSubmit(event) {
    const form = event.currentTarget;
    if (form.dataset.sendToHost) return;
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    if (button.disabled || !window.DocOSUsage.canExport(form)) return;

    const tool = form.dataset.localTool;
    const fields = Object.fromEntries(Array.from(new FormData(form)).filter(([, value]) => typeof value === "string"));
    const files = Array.from(form.querySelector('input[type="file"]').files);
    const label = button.textContent;
    button.disabled = true;
    button.textContent = "Working in your browser...";
    try {
      const zipName = cleanName(fields.output_basename, FALLBACK_NAMES.split, ".zip");
      const bytes = await run(tool, files, { ...fields, base_name: zipName.slice(0, -4) });
      const filename = tool === "split" ? zipName : cleanName(fields.output_filename, FALLBACK_NAMES[tool], ".pdf");
      save(bytes, filename, tool === "split" ? "application/zip" : "application/pdf");
      window.DocOSUsage.recordExport();
      show(form, `${filename} is ready in your downloads. It was made in this browser and was not uploaded.`);
    } catch (error) {
      show(form, error.message, { failed: true });
    } finally {
      button.textContent = label;
      button.disabled = false;
    }
  }

  startWorker();
  window.DocOSLocalTools = true;
  forms.forEach((form) => {
    form.addEventListener("submit", handleSubmit);
    // The page arrives with the button off, so a file is never uploaded because this script failed to load.
    if (!form.querySelector('input[type="file"][multiple]')) form.querySelector('button[type="submit"]').disabled = false;
  });
})();
