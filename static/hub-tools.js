(() => {
  const search = document.querySelector("#tool-search");
  const status = document.querySelector("#tool-search-status");
  const stage = document.querySelector(".home-stage");
  const caption = document.querySelector("[data-stage-caption]");
  const toolName = document.querySelector("[data-stage-tool]");
  const noTools = document.querySelector("[data-no-tools]");
  const links = Array.from(document.querySelectorAll(".tool-group a"));

  const show = (link) => {
    if (!link) return;
    stage.dataset.scene = link.dataset.scene;
    caption.textContent = link.dataset.caption;
    toolName.textContent = link.textContent.trim();
    links.forEach((item) => item.classList.toggle("is-shown", item === link));
  };
  const linkFor = (scene) => links.find((link) => link.dataset.scene === scene);

  // Phones have nothing to point with, so the sheet acts out a few tools once when the page opens.
  let timer = 0;
  const stopShow = () => window.clearTimeout(timer);
  const startShow = (scenes) => {
    const [scene, ...rest] = scenes;
    timer = window.setTimeout(() => {
      show(linkFor(scene));
      if (rest.length) startShow(rest);
    }, 1050);
  };

  links.forEach((link) => {
    const choose = () => {
      stopShow();
      show(link);
    };
    link.addEventListener("pointerenter", (event) => {
      if (event.pointerType === "mouse") choose();
    });
    link.addEventListener("focus", choose);
  });

  const update = () => {
    const words = search.value.toLowerCase().split(/\s+/).filter(Boolean);
    const matches = links.filter((link) => {
      const text = `${link.textContent} ${link.dataset.keywords}`.toLowerCase();
      const match = words.every((word) => text.includes(word));
      link.parentElement.hidden = !match;
      return match;
    });
    document.querySelectorAll(".tool-group").forEach((group) => {
      group.hidden = !group.querySelector("li:not([hidden])");
    });
    noTools.hidden = matches.length > 0;
    status.textContent = words.length ? `${matches.length} matching ${matches.length === 1 ? "tool" : "tools"}` : "";
    if (words.length) show(matches[0]);
    return matches;
  };

  search.addEventListener("input", () => {
    stopShow();
    update();
  });
  search.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && search.value) {
      event.preventDefault();
      search.value = "";
      update();
    } else if (event.key === "Enter" && search.value.trim()) {
      const [first] = update();
      if (first) window.location.assign(first.href);
    }
  });

  show(linkFor("sign"));
  if (search.value) update();
  else if (!window.matchMedia("(prefers-reduced-motion: reduce)").matches) startShow(["stamp", "redact", "rotate", "sign"]);
})();
