const batchTabs = Array.from(document.querySelectorAll(".workflow-tabs a"));
const batchTriggers = Array.from(document.querySelectorAll('.workflow-tabs a, .quick-steps a[href^="#batch-"], .quick-steps a[href="#watch-folder"]'));
const batchPanels = batchTabs
  .map((tab) => document.querySelector(tab.getAttribute("href")))
  .filter(Boolean);

function showBatchPanel(hash) {
  const targetHash = hash && document.querySelector(hash) ? hash : "#batch-compress";
  batchTabs.forEach((tab) => {
    const active = tab.getAttribute("href") === targetHash;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-current", active ? "page" : "false");
  });
  batchPanels.forEach((panel) => {
    panel.hidden = `#${panel.id}` !== targetHash;
  });
}

batchTriggers.forEach((trigger) => {
  trigger.addEventListener("click", (event) => {
    event.preventDefault();
    const hash = trigger.getAttribute("href");
    history.replaceState(null, "", hash);
    showBatchPanel(hash);
  });
});

showBatchPanel(window.location.hash);
