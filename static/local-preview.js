/* Draws page previews in the browser, for tools that never upload the file. */
(function () {
  const base = new URL("vendor/pdfjs/", document.currentScript.src);
  const PREVIEW_WIDTH = 320;

  // Load the engine and its worker with the page, so previews keep working if the connection drops.
  const engine = import(new URL("pdf.min.mjs", base)).then((pdfjs) => {
    pdfjs.GlobalWorkerOptions.workerSrc = new URL("pdf.worker.min.mjs", base).href;
    return { pdfjs, worker: new pdfjs.PDFWorker() };
  });
  engine.catch(() => {});

  function explain(error, password) {
    if (error?.name === "PasswordException") {
      return new Error(password ? "The password did not unlock this PDF." : "This PDF is encrypted. Enter the current password.");
    }
    return new Error("The pages cannot be shown in this browser. You can still set the pages by number.");
  }

  async function open(file, password) {
    const { pdfjs, worker } = await engine.catch((error) => {
      throw explain(error);
    });
    const task = pdfjs.getDocument({
      data: new Uint8Array(await file.arrayBuffer()),
      password: password || undefined,
      worker,
      // The security policy allows no WebAssembly, so scanned image formats use the script decoders.
      useWasm: false,
      wasmUrl: base.href,
    });
    let pdf;
    try {
      pdf = await task.promise;
    } catch (error) {
      throw explain(error, password);
    }
    const images = [];
    let queue = Promise.resolve();

    async function draw(number) {
      const page = await pdf.getPage(number);
      const viewport = page.getViewport({ scale: PREVIEW_WIDTH / page.getViewport({ scale: 1 }).width });
      const canvas = document.createElement("canvas");
      canvas.width = Math.ceil(viewport.width);
      canvas.height = Math.ceil(viewport.height);
      await page.render({ canvas, viewport, background: "#ffffff" }).promise;
      page.cleanup();
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.8));
      const url = URL.createObjectURL(blob);
      images.push(url);
      return url;
    }

    return {
      count: pdf.numPages,
      /** Draw one page at a time, which keeps memory low on phones. */
      image(number) {
        const drawn = queue.then(() => draw(number));
        queue = drawn.catch(() => {});
        return drawn;
      },
      close() {
        images.forEach((url) => URL.revokeObjectURL(url));
        task.destroy();
      },
    };
  }

  window.DocOSLocalPreview = { open };
})();
