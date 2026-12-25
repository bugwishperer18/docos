const metadataForm = document.querySelector("#metadata-form");
const metadataPdf = document.querySelector("#metadata-pdf");
const metadataPassword = document.querySelector("#metadata-password");
const metadataStatus = document.querySelector("#metadata-status");

const metadataFields = ["title", "author", "subject", "keywords", "creator", "producer"];

function setMetadataStatus(title, body, state = "") {
  metadataStatus.classList.toggle("is-success", state === "success");
  metadataStatus.classList.toggle("is-error", state === "error");
  metadataStatus.replaceChildren();
  const strong = document.createElement("strong");
  strong.textContent = title;
  const span = document.createElement("span");
  span.textContent = body;
  metadataStatus.append(strong, span);
}

function fillMetadata(values = {}) {
  metadataFields.forEach((field) => {
    const input = metadataForm.elements[field];
    if (input) input.value = values[field] || "";
  });
}

async function inspectMetadata() {
  const file = metadataPdf.files?.[0];
  if (!file) {
    fillMetadata();
    setMetadataStatus("No PDF inspected yet", "Choose a PDF to read its document information.");
    return;
  }

  setMetadataStatus("Reading metadata", "Inspecting the selected PDF on this DocOS request.");
  const data = new FormData();
  data.append("pdf", file);
  data.append("password", metadataPassword.value || "");

  try {
    const response = await fetch("/metadata/inspect", { method: "POST", body: data });
    const payload = await response.json();
    if (!response.ok || !payload.ok) throw new Error(payload.error || "Could not inspect this PDF.");
    fillMetadata(payload.metadata);
    setMetadataStatus("Metadata loaded", `${payload.pages} ${payload.pages === 1 ? "page" : "pages"} inspected. Edit any field before export.`, "success");
  } catch (error) {
    fillMetadata();
    setMetadataStatus("Metadata unavailable", error.message, "error");
  }
}

metadataPdf?.addEventListener("change", inspectMetadata);
metadataPassword?.addEventListener("change", inspectMetadata);
