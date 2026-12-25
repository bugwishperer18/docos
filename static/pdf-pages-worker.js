/* Runs page tools off the main thread, so large files do not freeze the page. */
importScripts("vendor/pdf-lib.min.js", "vendor/fflate.js", "pdf-pages.js");

function zipParts(parts, baseName) {
  const used = new Set();
  const entries = {};
  parts.forEach(({ label, bytes }) => {
    const stem = `${baseName}-${label.replace(/[^0-9A-Za-z_-]+/g, "_").replace(/^_+|_+$/g, "") || "pages"}`;
    let entry = `${stem}.pdf`;
    for (let number = 2; used.has(entry); number += 1) entry = `${stem}-copy-${number}.pdf`;
    used.add(entry);
    entries[entry] = bytes;
  });
  // The PDFs are already compressed.
  return fflate.zipSync(entries, { level: 0 });
}

self.addEventListener("message", async ({ data }) => {
  const { id, tool, files, settings } = data;
  try {
    const sources = await Promise.all(
      files.map(async (file) => ({ name: file.name, bytes: new Uint8Array(await file.arrayBuffer()) })),
    );
    const result = await DocOSPages[tool](tool === "join" ? sources : sources[0].bytes, settings);
    const bytes = tool === "split" ? zipParts(result, settings.base_name) : result;
    self.postMessage({ id, bytes }, [bytes.buffer]);
  } catch (error) {
    const message = error?.friendly ? error.message : "Your browser could not finish this file. It may be too large for this device.";
    self.postMessage({ id, error: message });
  }
});
self.postMessage({ ready: true });
