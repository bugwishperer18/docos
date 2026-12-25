(() => {
  const groups = [...document.querySelectorAll("[data-target-size-group]")];
  if (!groups.length) {
    const target = document.querySelector("[data-target-size]");
    const unit = document.querySelector("[data-target-unit]");
    if (target && unit) groups.push(target.closest("form") || document.body);
  }

  groups.forEach((group) => {
    const target = group.querySelector("[data-target-size]");
    const unit = group.querySelector("[data-target-unit]");
    const adjacentHelp = group.nextElementSibling?.matches?.("[data-target-size-help]")
      ? group.nextElementSibling
      : null;
    const help = group.querySelector("[data-target-size-help]") || adjacentHelp;
    if (!target || !unit) return;
    const syncTargetConstraint = () => {
      const usesKilobytes = unit.value === "KB";
      target.min = usesKilobytes ? "40" : "0.04";
      target.step = usesKilobytes ? "1" : "0.01";
      target.placeholder = usesKilobytes ? "e.g. 500" : "e.g. 8";
      if (help) {
        help.textContent = usesKilobytes
          ? "Minimum target: 40 KB. Exact target sizes are not always possible."
          : "Minimum target: 0.04 MB. Exact target sizes are not always possible.";
      }
    };
    unit.addEventListener("change", syncTargetConstraint);
    syncTargetConstraint();
  });
})();
