(() => {
  if (!window.akCompanion) return;

  const card = document.getElementById("agent-owner-controls");
  const modelCard = document.getElementById("rigged-model-card");
  const nameInput = document.getElementById("agent-name");
  const wakeInput = document.getElementById("wake-name");
  const avatarStyle = document.getElementById("avatar-style");
  const avatarScale = document.getElementById("avatar-scale");
  const avatarScaleValue = document.getElementById("avatar-scale-value");
  const personality = document.getElementById("personality-style");
  const movement = document.getElementById("movement-level");
  const language = document.getElementById("preferred-language");
  const proactive = document.getElementById("proactive-speech");
  const save = document.getElementById("save-agent-settings");
  const result = document.getElementById("agent-settings-result");

  const importModel = document.getElementById("import-rigged-model");
  const modelName = document.getElementById("rigged-model-name");
  const modelMeta = document.getElementById("rigged-model-meta");
  const modelResult = document.getElementById("rigged-model-result");

  if (!card || !modelCard || !nameInput || !wakeInput || !avatarScale || !save) return;

  let paired = false;

  function setResult(element, value, isError = false) {
    if (!element) return;
    element.textContent = String(value || "");
    element.style.color = isError ? "#ffb4ab" : "";
  }

  function applyProfile(profile) {
    nameInput.value = String(profile.assistant_name || "Executive Companion");
    wakeInput.value = String(profile.wake_name || "Astra");
    avatarStyle.value = String(profile.avatar_id || "corporate_female_suit");
    avatarScale.value = String(Number(profile.avatar_scale || 100));
    avatarScaleValue.textContent = `${avatarScale.value}%`;
    personality.value = String(profile.personality_style || "adaptive");
    movement.value = String(profile.movement_level || "normal");
    language.value = String(profile.preferred_language || "roman_ur");
    proactive.checked = profile.proactive_speech === true;
  }

  function applyModelInfo(info) {
    if (info?.installed) {
      modelName.textContent = String(info.original_name || "Imported rigged avatar");
      const mb = Number(info.size_bytes || 0) / (1024 * 1024);
      const hash = String(info.sha256 || "").slice(0, 12);
      modelMeta.textContent =
        `${String(info.format || "").toUpperCase()} · ${mb.toFixed(1)} MB · SHA ${hash}…`;
      return;
    }

    modelName.textContent = "Development female rig reference";
    modelMeta.textContent =
      "Real skeleton engine is active. Import the final licensed corporate female pant-coat VRM/GLB here.";
  }

  async function loadModelInfo() {
    try {
      const info = await window.akCompanion.avatarModelInfo();
      applyModelInfo(info || {});
      setResult(modelResult, "");
    } catch (error) {
      setResult(
        modelResult,
        error instanceof Error ? error.message : "Could not read avatar model status.",
        true,
      );
    }
  }

  async function loadProfile() {
    if (!paired) return;
    try {
      const next = await window.akCompanion.voiceProfile();
      applyProfile(next || {});
      card.classList.remove("hidden");
      modelCard.classList.remove("hidden");
      setResult(result, "");
      await loadModelInfo();
    } catch (error) {
      setResult(
        result,
        error instanceof Error ? error.message : "Could not load agent settings.",
        true,
      );
    }
  }

  avatarScale.addEventListener("input", () => {
    avatarScaleValue.textContent = `${avatarScale.value}%`;
  });

  importModel?.addEventListener("click", async () => {
    importModel.disabled = true;
    setResult(modelResult, "Opening secure model picker…");
    try {
      const info = await window.akCompanion.avatarImportModel();
      applyModelInfo(info || {});
      setResult(
        modelResult,
        info?.installed
          ? "Rigged corporate avatar imported. Visible agent will reload it automatically."
          : "No new model selected.",
      );
    } catch (error) {
      setResult(
        modelResult,
        error instanceof Error ? error.message : "Could not import rigged avatar.",
        true,
      );
    } finally {
      importModel.disabled = false;
    }
  });

  save.addEventListener("click", async () => {
    const assistantName = nameInput.value.trim();
    const wakeName = wakeInput.value.trim();

    if (!assistantName || !wakeName) {
      setResult(result, "Agent name and wake name are required.", true);
      return;
    }

    save.disabled = true;
    setResult(result, "Saving…");
    try {
      const next = await window.akCompanion.voiceProfileUpdate({
        assistant_name: assistantName,
        wake_name: wakeName,
        preferred_language: language.value,
        use_company_brain: true,
        avatar_id: avatarStyle.value,
        avatar_scale: Number(avatarScale.value),
        personality_style: personality.value,
        movement_level: movement.value,
        proactive_speech: proactive.checked,
        activation_mode: "wake_name",
      });
      applyProfile(next || {});
      setResult(result, "Agent settings saved.");
    } catch (error) {
      setResult(
        result,
        error instanceof Error ? error.message : "Could not save agent settings.",
        true,
      );
    } finally {
      save.disabled = false;
    }
  });

  if (typeof window.akCompanion.onAvatarModelChanged === "function") {
    window.akCompanion.onAvatarModelChanged((info) => applyModelInfo(info || {}));
  }

  window.akCompanion.onSnapshot((snapshot) => {
    const nextPaired = snapshot?.paired === true;
    if (nextPaired !== paired) {
      paired = nextPaired;
      if (paired) {
        card.classList.remove("hidden");
        modelCard.classList.remove("hidden");
        void loadProfile();
      } else {
        card.classList.add("hidden");
        modelCard.classList.add("hidden");
      }
    }
  });

  window.akCompanion.getSnapshot()
    .then((snapshot) => {
      paired = snapshot?.paired === true;
      if (paired) {
        card.classList.remove("hidden");
        modelCard.classList.remove("hidden");
        void loadProfile();
      }
    })
    .catch(() => {});
})();
