const canvas = document.querySelector("#signature-canvas");
const clearButton = document.querySelector("#clear-signature");
const signatureData = document.querySelector("#signature-data");

if (canvas) {
  const context = canvas.getContext("2d");
  let drawing = false;
  let hasInk = false;

  function updateSignatureData() {
    signatureData.value = hasInk ? canvas.toDataURL("image/png") : "";
  }

  function point(event) {
    const rect = canvas.getBoundingClientRect();
    const source = event.touches ? event.touches[0] : event;
    return {
      x: (source.clientX - rect.left) * (canvas.width / rect.width),
      y: (source.clientY - rect.top) * (canvas.height / rect.height),
    };
  }

  function start(event) {
    event.preventDefault();
    drawing = true;
    const current = point(event);
    context.beginPath();
    context.moveTo(current.x, current.y);
  }

  function draw(event) {
    if (!drawing) return;
    event.preventDefault();
    const current = point(event);
    context.lineWidth = 5;
    context.lineCap = "round";
    context.lineJoin = "round";
    context.strokeStyle = "#15181c";
    context.lineTo(current.x, current.y);
    context.stroke();
    hasInk = true;
    updateSignatureData();
  }

  function stop() {
    drawing = false;
  }

  canvas.addEventListener("mousedown", start);
  canvas.addEventListener("mousemove", draw);
  window.addEventListener("mouseup", stop);
  canvas.addEventListener("touchstart", start, { passive: false });
  canvas.addEventListener("touchmove", draw, { passive: false });
  window.addEventListener("touchend", stop);
  clearButton.addEventListener("click", () => {
    context.clearRect(0, 0, canvas.width, canvas.height);
    hasInk = false;
    updateSignatureData();
  });
}
