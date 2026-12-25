(() => {
  const forms = document.querySelectorAll("form[data-preset-scope]");
  const STORAGE_PREFIX = "docos:presets:";

  const readPresets = (scope) => {
    try {
      const stored = localStorage.getItem(`${STORAGE_PREFIX}${scope}`);
      return stored ? JSON.parse(stored) : [];
    } catch {
      return [];
    }
  };

  const writePresets = (scope, presets) => {
    localStorage.setItem(`${STORAGE_PREFIX}${scope}`, JSON.stringify(presets));
  };

  const selectedFields = (form) => {
    return (form.dataset.presetFields || "")
      .split(",")
      .map((name) => name.trim())
      .filter(Boolean);
  };

  const fieldValue = (form, name) => {
    const controls = Array.from(form.elements).filter((control) => control.name === name);
    if (!controls.length) return "";
    if (controls[0].type === "radio") {
      return controls.find((control) => control.checked)?.value || "";
    }
    if (controls[0].type === "checkbox") {
      return controls[0].checked;
    }
    return controls[0].value;
  };

  const setFieldValue = (form, name, value) => {
    const controls = Array.from(form.elements).filter((control) => control.name === name);
    controls.forEach((control) => {
      if (control.type === "radio") {
        control.checked = control.value === value;
      } else if (control.type === "checkbox") {
        control.checked = Boolean(value);
      } else {
        control.value = value ?? "";
      }
      control.dispatchEvent(new Event("input", { bubbles: true }));
      control.dispatchEvent(new Event("change", { bubbles: true }));
    });
  };

  const captureSettings = (form) => {
    return selectedFields(form).reduce((settings, name) => {
      settings[name] = fieldValue(form, name);
      return settings;
    }, {});
  };

  const applySettings = (form, settings) => {
    Object.entries(settings || {}).forEach(([name, value]) => setFieldValue(form, name, value));
  };

  const renderOptions = (select, presets) => {
    select.innerHTML = "";
    const empty = document.createElement("option");
    empty.value = "";
    empty.textContent = presets.length ? "Choose preset" : "No presets saved";
    select.append(empty);
    presets.forEach((preset) => {
      const option = document.createElement("option");
      option.value = preset.id;
      option.textContent = preset.name;
      select.append(option);
    });
  };

  const message = (node, text) => {
    node.textContent = text;
    window.clearTimeout(node.dataset.timer);
    node.dataset.timer = window.setTimeout(() => {
      node.textContent = "Presets stay in this browser and never upload.";
    }, 2400);
  };

  forms.forEach((form) => {
    const scope = form.dataset.presetScope;
    const root = form.querySelector("[data-preset-root]");
    if (!scope || !root) return;

    root.innerHTML = `
      <div class="preset-heading">
        <div>
          <p class="section-kicker">Presets</p>
          <h3>Save repeat settings</h3>
        </div>
      </div>
      <div class="preset-save-row">
        <label class="field preset-name-field">
          <span>Preset name</span>
          <input type="text" data-preset-name placeholder="Web delivery">
        </label>
        <button class="secondary" type="button" data-preset-save>Save</button>
      </div>
      <div class="preset-apply-row">
        <label class="field">
          <span>Saved preset</span>
          <select data-preset-select></select>
        </label>
        <div class="preset-actions">
          <button class="secondary" type="button" data-preset-apply>Apply</button>
          <button class="secondary danger-outline" type="button" data-preset-delete>Delete</button>
        </div>
      </div>
      <p class="fine-print" data-preset-status>Presets stay in this browser and never upload.</p>
    `;

    const nameInput = root.querySelector("[data-preset-name]");
    const select = root.querySelector("[data-preset-select]");
    const saveButton = root.querySelector("[data-preset-save]");
    const applyButton = root.querySelector("[data-preset-apply]");
    const deleteButton = root.querySelector("[data-preset-delete]");
    const status = root.querySelector("[data-preset-status]");

    let presets = readPresets(scope);
    renderOptions(select, presets);

    saveButton.addEventListener("click", () => {
      const name = nameInput.value.trim();
      if (!name) {
        message(status, "Name the preset before saving.");
        nameInput.focus();
        return;
      }

      const existing = presets.find((preset) => preset.name.toLowerCase() === name.toLowerCase());
      const saved = {
        id: existing?.id || `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        name,
        settings: captureSettings(form),
      };

      presets = existing
        ? presets.map((preset) => (preset.id === existing.id ? saved : preset))
        : [...presets, saved];
      presets.sort((a, b) => a.name.localeCompare(b.name));
      writePresets(scope, presets);
      renderOptions(select, presets);
      select.value = saved.id;
      message(status, existing ? "Preset updated." : "Preset saved.");
    });

    applyButton.addEventListener("click", () => {
      const preset = presets.find((item) => item.id === select.value);
      if (!preset) {
        message(status, "Choose a preset to apply.");
        return;
      }
      applySettings(form, preset.settings);
      message(status, `${preset.name} applied.`);
    });

    deleteButton.addEventListener("click", () => {
      const preset = presets.find((item) => item.id === select.value);
      if (!preset) {
        message(status, "Choose a preset to delete.");
        return;
      }
      presets = presets.filter((item) => item.id !== preset.id);
      writePresets(scope, presets);
      renderOptions(select, presets);
      message(status, `${preset.name} deleted.`);
    });
  });
})();
