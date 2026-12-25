const outputSuffixes = [
  ["/batch/compress", "batch compressed"],
  ["/batch/stamp", "batch stamped"],
  ["/batch/convert", "batch converted"],
  ["/batch/organize", "batch organized"],
  ["/batch/lock", "batch locked"],
  ["/batch/ocr", "batch ocr"],
  ["/convert/pdf-to-jpg", "jpg pages"],
  ["/convert/pdf-to-word", "converted"],
  ["/compress", "compressed"],
  ["/organize", "organized"],
  ["/rotate", "rotated"],
  ["/crop", "cropped"],
  ["/number", "numbered"],
  ["/page-numbers", "numbered"],
  ["/clean", "cleaned"],
  ["/text", "text"],
  ["/extract-text", "text"],
  ["/pdf-to-text", "text"],
  ["/forms", "filled"],
  ["/fill-pdf", "filled"],
  ["/ocr", "ocr"],
  ["/flatten", "flattened"],
  ["/redact", "redacted"],
  ["/metadata", "metadata"],
  ["/lock", "locked"],
  ["/unlock", "unlocked"],
  ["/sign", "signed"],
  ["/stamp", "stamped"],
  ["/join", "joined"],
  ["/split", "split"],
  ["/press", "press"],
  ["/image-to-pdf", "press"],
];

function filenameStem(name) {
  return (name || "")
    .replace(/\.[^/.]+$/, "")
    .replace(/[_-]+/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function outputExtension(field) {
  if (field.name === "output_basename") return "";
  const match = (field.value || "").match(/(\.[A-Za-z0-9]+)$/);
  return match ? match[1].toLowerCase() : ".pdf";
}

function actionSuffix(form) {
  const action = new URL(form.getAttribute("action") || window.location.pathname, window.location.origin).pathname;
  return outputSuffixes.find(([path]) => action.startsWith(path))?.[1] || "docos";
}

function primaryFileInput(form) {
  return Array.from(form.querySelectorAll('input[type="file"]'))
    .find((input) => input.files?.length && ["pdf", "pdfs", "images", "document", "presentation"].includes(input.name));
}

function updateOutputFilename(fileInput) {
  const form = fileInput.closest("form");
  if (!form) return;
  const output = form.querySelector('input[name="output_filename"], input[name="output_basename"]');
  const source = primaryFileInput(form);
  if (!output || !source?.files?.length || output.dataset.userEdited === "true") return;

  const stem = filenameStem(source.files[0].name);
  if (!stem) return;
  const generated = `${stem} ${actionSuffix(form)}${outputExtension(output)}`;
  if (!output.value || output.value === output.dataset.initialValue || output.value === output.dataset.autoFilename) {
    output.value = generated;
    output.dataset.autoFilename = generated;
  }
}

document.querySelectorAll('input[name="output_filename"], input[name="output_basename"]').forEach((output) => {
  output.dataset.initialValue = output.value || "";
  output.addEventListener("input", () => {
    output.dataset.userEdited = output.value === output.dataset.autoFilename ? "false" : "true";
  });
});

document.querySelectorAll('input[type="file"]').forEach((input) => {
  input.addEventListener("change", () => updateOutputFilename(input));
});

window.DocOSFilenames = {
  update: updateOutputFilename,
};
