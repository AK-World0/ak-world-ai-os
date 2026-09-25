(() => {
  if (!window.akCompanion) return;

  const card = document.getElementById("agent-owner-controls");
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

  if (!card || !nameInput || !wakeInput || !avatarScale || !save) return;

  let paired = false;

  function setResult(value, isError = false) {
    if (!result) return;
    result.textContent = String(value || "");
    result.style.color = isError ? "#ffb4ab" : "";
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

  async function loadProfile() {
    if (!paired) return;
    try {
      const next = await window.akCompanion.voiceProfile();
      applyProfile(next || {});
      card.classList.remove("hidden");
      setResult("");
    } catch (error) {
      setResult(
        error instanceof Error ? error.message : "Could not load agent settings.",
        true,
      );
    }
  }

  avatarScale.addEventListener("input", () => {
    avatarScaleValue.textContent = `${avatarScale.value}%`;
  });

  save.addEventListener("click", async () => {
    const assistantName = nameInput.value.trim();
    const wakeName = wakeInput.value.trim();

    if (!assistantName || !wakeName) {
      setResult("Agent name and wake name are required.", true);
      return;
    }

    save.disabled = true;
    setResult("Saving…");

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
      setResult("Agent settings saved.");
    } catch (error) {
      setResult(
        error instanceof Error ? error.message : "Could not save agent settings.",
        true,
      );
    } finally {
      save.disabled = false;
    }
  });

  window.akCompanion.onSnapshot((snapshot) => {
    const nextPaired = snapshot?.paired === true;

    if (nextPaired !== paired) {
      paired = nextPaired;

      if (paired) {
        card.classList.remove("hidden");
        void loadProfile();
      } else {
        card.classList.add("hidden");
      }
    }
  });

  window.akCompanion.getSnapshot()
    .then((snapshot) => {
      paired = snapshot?.paired === true;

      if (paired) {
        card.classList.remove("hidden");
        void loadProfile();
      }
    })
    .catch(() => {});
})();
