const imageInput = document.querySelector("#images");
const imageList = document.querySelector("#image-list");
const imageEmpty = document.querySelector("#image-empty-state");
const imageCount = document.querySelector("#image-count");
const summaryImages = document.querySelector("#summary-images");
const summaryImageSize = document.querySelector("#summary-image-size");
const summaryTarget = document.querySelector("#summary-target");
const targetSize = document.querySelector("#target-size");
const targetUnit = document.querySelector("#target-unit");
const imageBuildButton = document.querySelector("#image-build-button");

let images = [];

function releaseImageUrls(items) {
  items.forEach((item) => {
    if (item.previewUrl) URL.revokeObjectURL(item.previewUrl);
  });
}

function formatBytes(bytes) {
  if (!bytes) return "0 KB";
  const units = ["B", "KB", "MB", "GB"];
  const exponent = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const value = bytes / 1024 ** exponent;
  return `${value >= 10 || exponent === 0 ? value.toFixed(0) : value.toFixed(1)} ${units[exponent]}`;
}

function imageLabel(count) {
  return `${count} ${count === 1 ? "image" : "images"}`;
}

function syncImageInput() {
  const transfer = new DataTransfer();
  images.forEach((item) => transfer.items.add(item.file));
  imageInput.files = transfer.files;
}

function updateSummary() {
  const count = images.length;
  const totalSize = images.reduce((sum, item) => sum + item.file.size, 0);
  imageCount.textContent = imageLabel(count);
  summaryImages.textContent = count;
  summaryImageSize.textContent = formatBytes(totalSize);
  summaryTarget.textContent = `${targetSize.value || 0} ${targetUnit.value}`;
  imageBuildButton.disabled = count === 0;
}

function removeImage(index) {
  const [removed] = images.splice(index, 1);
  releaseImageUrls([removed]);
  syncImageInput();
  renderImages();
}

function moveImage(from, to) {
  if (to < 0 || to >= images.length) return;
  const [item] = images.splice(from, 1);
  images.splice(to, 0, item);
  syncImageInput();
  renderImages();
}

function renderImages() {
  imageList.innerHTML = "";
  imageEmpty.hidden = images.length > 0;

  images.forEach((item, index) => {
    const row = document.createElement("li");
    row.className = "file-row image-row press-image-row";

    const position = document.createElement("div");
    position.className = "position";
    position.textContent = index + 1;

    const filename = document.createElement("div");
    filename.className = "filename";
    const name = document.createElement("strong");
    name.textContent = item.file.name;
    const meta = document.createElement("span");
    meta.textContent = `${item.file.type || "Image"}, ${formatBytes(item.file.size)}`;
    filename.append(name, meta);

    const thumb = document.createElement("a");
    thumb.className = "image-thumb";
    thumb.href = item.previewUrl;
    thumb.target = "_blank";
    thumb.rel = "noopener noreferrer";
    thumb.title = `Preview ${item.file.name}`;
    const previewImage = document.createElement("img");
    previewImage.src = item.previewUrl;
    previewImage.alt = `Preview of ${item.file.name}`;
    thumb.append(previewImage);

    const editControls = document.createElement("div");
    editControls.className = "image-edit-controls";

    const rotationLabel = document.createElement("label");
    rotationLabel.className = "mini-field";
    const rotationText = document.createElement("span");
    rotationText.textContent = "Rotate";
    const rotation = document.createElement("select");
    rotation.name = "rotate_degrees";
    [
      ["0", "None"],
      ["90", "90 deg CW"],
      ["180", "180 deg"],
      ["270", "90 deg CCW"],
    ].forEach(([value, label]) => {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = label;
      if (item.rotation === value) option.selected = true;
      rotation.append(option);
    });
    rotation.addEventListener("change", () => {
      item.rotation = rotation.value;
    });
    rotationLabel.append(rotationText, rotation);

    const cropLabel = document.createElement("label");
    cropLabel.className = "mini-field";
    const cropText = document.createElement("span");
    cropText.textContent = "Crop";
    const crop = document.createElement("select");
    crop.name = "crop_mode";
    [
      ["original", "Original"],
      ["square", "Square"],
      ["portrait", "4:5 Portrait"],
      ["landscape", "16:9 Wide"],
    ].forEach(([value, label]) => {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = label;
      if (item.crop === value) option.selected = true;
      crop.append(option);
    });
    crop.addEventListener("change", () => {
      item.crop = crop.value;
    });
    cropLabel.append(cropText, crop);

    editControls.append(rotationLabel, cropLabel);

    const actions = document.createElement("div");
    actions.className = "row-actions";
    const up = document.createElement("button");
    up.type = "button";
    up.className = "icon-button";
    up.textContent = "↑";
    up.title = "Move up";
    up.disabled = index === 0;
    up.addEventListener("click", () => moveImage(index, index - 1));
    const down = document.createElement("button");
    down.type = "button";
    down.className = "icon-button";
    down.textContent = "↓";
    down.title = "Move down";
    down.disabled = index === images.length - 1;
    down.addEventListener("click", () => moveImage(index, index + 1));
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "icon-button danger-button";
    remove.textContent = "×";
    remove.title = "Remove";
    remove.setAttribute("aria-label", `Remove ${item.file.name}`);
    remove.addEventListener("click", () => removeImage(index));
    const preview = document.createElement("a");
    preview.className = "icon-button preview-button";
    preview.href = item.previewUrl;
    preview.target = "_blank";
    preview.rel = "noopener noreferrer";
    preview.textContent = "↗";
    preview.title = "Preview";
    preview.setAttribute("aria-label", `Preview ${item.file.name}`);
    actions.append(preview, up, down, remove);

    row.append(position, thumb, filename, editControls, actions);
    imageList.append(row);
  });

  updateSummary();
}

function setImages(files) {
  releaseImageUrls(images);
  images = Array.from(files)
    .filter((file) => file.type.startsWith("image/"))
    .map((file) => ({ file, rotation: "0", crop: "original", previewUrl: URL.createObjectURL(file) }));
  syncImageInput();
  renderImages();
}

imageInput.addEventListener("change", () => {
  setImages(imageInput.files);
});

[targetSize, targetUnit].forEach((control) => {
  control.addEventListener("input", updateSummary);
  control.addEventListener("change", updateSummary);
});

window.addEventListener("pagehide", () => releaseImageUrls(images));

renderImages();
