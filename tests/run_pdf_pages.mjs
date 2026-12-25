// Runs the in-browser page tools in Node for the unit tests: node run_pdf_pages.mjs job.json
import { readFileSync, writeFileSync } from "node:fs";
import { runInThisContext } from "node:vm";

const root = new URL("../static/", import.meta.url);
for (const file of ["vendor/pdf-lib.min.js", "pdf-pages.js"]) {
  runInThisContext(`(function (exports, module, define) {${readFileSync(new URL(file, root), "utf8")}\n}).call(globalThis)`, { filename: file });
}

const job = JSON.parse(readFileSync(process.argv[2], "utf8"));
const sources = job.sources.map((source) => ({ name: source.name, bytes: new Uint8Array(readFileSync(source.path)) }));
try {
  const input = job.tool === "join" ? sources : sources[0].bytes;
  const result = await globalThis.DocOSPages[job.tool](input, job.settings);
  const parts = job.tool === "split" ? result : [{ label: "", bytes: result }];
  parts.forEach((part, index) => writeFileSync(`${job.output}-${index}.pdf`, part.bytes));
  console.log(JSON.stringify({ parts: parts.map((part) => part.label) }));
} catch (error) {
  console.log(JSON.stringify({ error: error.message, stack: error.stack }));
}
