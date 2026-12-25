const formsInput = document.querySelector("#forms-pdf");
const formsPassword = document.querySelector("#forms-password");
const formsStatus = document.querySelector("#forms-status");
const formsValues = document.querySelector("#forms-values");
const formsCount = document.querySelector("[data-forms-count]");
const formsFieldList = document.querySelector("#forms-field-list");

function setFormsStatus(title, detail, tone = "") {
  if (!formsStatus) return;
  const toneClass = tone ? `is-${tone}` : "";
  formsStatus.className = `status-note ${toneClass}`.trim();
  formsStatus.innerHTML = `<strong>${title}</strong><span>${detail}</span>`;
}

function setFormsCount(label) {
  if (formsCount) formsCount.textContent = label;
}

function fieldValueObject(fields) {
  return fields.reduce((values, field) => {
    values[field.name] = field.value || "";
    return values;
  }, {});
}

function syncJsonFromRows() {
  if (!formsValues || !formsFieldList) return;
  const values = {};
  formsFieldList.querySelectorAll("[data-form-field-name]").forEach((input) => {
    values[input.dataset.formFieldName] = input.value;
  });
  formsValues.value = JSON.stringify(values, null, 2);
}

function renderFieldRows(fields) {
  if (!formsFieldList) return;
  formsFieldList.innerHTML = "";
  fields.forEach((field) => {
    const row = document.createElement("label");
    row.className = "field form-field-row";
    const label = document.createElement("span");
    label.textContent = `${field.name}, ${field.type}`;
    const input = document.createElement("input");
    input.type = "text";
    input.value = field.value || "";
    input.dataset.formFieldName = field.name;
    input.disabled = field.type !== "text";
    if (input.disabled) {
      input.placeholder = "Unsupported in this version";
      input.title = "DocOS currently supports direct editing for text fields. Use advanced JSON only if you know this field can be filled safely.";
    }
    input.addEventListener("input", syncJsonFromRows);
    row.append(label, input);
    formsFieldList.append(row);
  });
  syncJsonFromRows();
}

async function inspectPdfForm() {
  const file = formsInput?.files?.[0];
  if (!file) return;
  setFormsStatus("Inspecting form fields", "Reading fillable fields from this PDF.");
  setFormsCount("Inspecting");

  const payload = new FormData();
  payload.append("pdf", file);
  if (formsPassword?.value) payload.append("password", formsPassword.value);

  try {
    const response = await fetch("/fill-pdf/inspect", { method: "POST", body: payload });
    const result = await response.json();
    if (!response.ok || !result.ok) throw new Error(result.error || "Could not inspect this PDF form.");

    formsValues.value = JSON.stringify(fieldValueObject(result.fields), null, 2);
    renderFieldRows(result.fields);
    const label = `${result.fields.length} ${result.fields.length === 1 ? "field" : "fields"}`;
    setFormsCount(label);
    setFormsStatus("Form fields found", `${label} detected across ${result.pages} ${result.pages === 1 ? "page" : "pages"}.`, "success");
  } catch (error) {
    formsValues.value = "";
    if (formsFieldList) formsFieldList.innerHTML = "";
    setFormsCount("None");
    setFormsStatus("No fillable fields found", error.message, "error");
  }
}

formsInput?.addEventListener("change", inspectPdfForm);
formsPassword?.addEventListener("change", inspectPdfForm);
