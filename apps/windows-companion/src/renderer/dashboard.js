import { AVATAR_CATALOG, avatarById } from "./avatar-catalog.js";

(() => {
  if (!window.akCompanion) return;

  let snapshot = null;
  let profile = null;
  let local = null;
  let briefing = null;
  let selectedAvatar = "executive_female_1";

  const q = (id) => document.getElementById(id);
  const navButtons = [...document.querySelectorAll(".nav-item")];
  const pages = [...document.querySelectorAll(".panel-page")];

  const pageTitles = {
    overview: "Executive overview",
    identity: "Agent identity",
    avatars: "Avatar studio",
    voice: "Voice & language",
    role: "Role & personality",
    proactive: "Startup & proactive behaviour",
    brain: "Brain & memory",
    workforce: "Work & agents",
    devices: "Devices & controls",
    governance: "Permissions & approvals",
    privacy: "Privacy & emergency",
  };

  function message(text, error = false) {
    const el = q("global-message");
    if (!text) {
      el.classList.add("hidden");
      el.textContent = "";
      return;
    }
    el.textContent = text;
    el.classList.remove("hidden");
    el.classList.toggle("error", error);
  }

  function readableError(error) {
    const value = error instanceof Error ? error.message : String(error || "Request failed.");
    return value.length > 420 ? `${value.slice(0, 417)}…` : value;
  }

  function nav(target) {
    navButtons.forEach((button) =>
      button.classList.toggle("active", button.dataset.target === target),
    );
    pages.forEach((page) =>
      page.classList.toggle("active", page.dataset.page === target),
    );
    q("page-title").textContent = pageTitles[target] || "Executive Companion";
  }

  navButtons.forEach((button) => {
    button.addEventListener("click", () => nav(button.dataset.target));
  });

  function languageLabel(value) {
    return ({
      roman_ur: "Roman Urdu",
      en: "English",
      ur: "Urdu",
      hi: "Hindi",
      zh: "Chinese",
    })[value] || value || "—";
  }

  function roleLabel(value) {
    return ({
      ai_ceo: "AI CEO",
      executive_pa: "Executive PA",
      work_assistant: "Work Assistant",
      sales: "Sales Agent",
      customer_service: "Customer Service",
      research: "Research",
      entertainment: "Entertainment",
      custom: "Custom",
    })[value] || value || "—";
  }

  function formatTime(value) {
    if (!value) return "";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    return date.toLocaleString([], {
      weekday: "short",
      hour: "2-digit",
      minute: "2-digit",
    });
  }

  function renderAvatarCards() {
    const grid = q("avatar-grid");
    grid.textContent = "";

    for (const item of AVATAR_CATALOG) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "avatar-card";
      button.dataset.avatarId = item.id;
      button.innerHTML = `<strong>${item.name}</strong><small>${item.category} · ${item.presentation} · ${item.outfit}</small>`;
      button.addEventListener("click", () => {
        selectedAvatar = item.id;
        renderAvatarSelection();
      });
      grid.appendChild(button);
    }

    const custom = document.createElement("button");
    custom.type = "button";
    custom.className = "avatar-card";
    custom.dataset.avatarId = "custom";
    custom.innerHTML = "<strong>Custom licensed avatar</strong><small>Owner-imported VRM / GLB</small>";
    custom.addEventListener("click", () => {
      selectedAvatar = "custom";
      renderAvatarSelection();
    });
    grid.appendChild(custom);

    renderAvatarSelection();
  }

  function renderAvatarSelection() {
    document.querySelectorAll(".avatar-card").forEach((item) => {
      item.classList.toggle("selected", item.dataset.avatarId === selectedAvatar);
    });
    const display = selectedAvatar === "custom"
      ? "Custom Avatar"
      : avatarById(selectedAvatar).name;
    q("hero-avatar").textContent = display;
  }

  function setSelect(id, value, fallback) {
    const el = q(id);
    const desired = String(value ?? "");
    const exists = [...el.options].some((option) => option.value === desired);
    el.value = exists ? desired : fallback;
  }

  function applyProfile(value) {
    profile = value || {};
    const requestedAvatar = String(profile.avatar_id || "executive_female_1");
    selectedAvatar = requestedAvatar === "custom" || AVATAR_CATALOG.some((item) => item.id === requestedAvatar)
      ? requestedAvatar
      : "executive_female_1";

    q("agent-name").value = String(profile.assistant_name || "Executive Companion");
    q("wake-name").value = String(profile.wake_name || "Astra");
    const effectiveScale = Number(local?.avatar_scale ?? profile.avatar_scale ?? 100);
    q("avatar-scale").value = String(Math.max(20, Math.min(180, effectiveScale || 100)));
    q("avatar-scale-value").textContent = `${q("avatar-scale").value}%`;
    setSelect("movement-level", profile.movement_level, "normal");
    setSelect("voice-gender", profile.voice_gender, "female");
    q("voice-name").value = String(profile.voice_name || "");
    const speakingRate = Number(profile.speaking_rate || 1.0);
    setSelect("speaking-rate", speakingRate === 1 ? "1.0" : String(speakingRate), "1.0");
    setSelect("preferred-language", profile.preferred_language, "roman_ur");
    setSelect("agent-role", profile.agent_role, "ai_ceo");
    setSelect("personality-style", profile.personality_style, "adaptive");
    setSelect("greeting-style", profile.greeting_style, "hello");
    q("custom-greeting").value = String(profile.custom_greeting || "");
    q("startup-briefing").checked = profile.startup_briefing !== false;
    q("proactive-speech").checked = profile.proactive_speech === true;
    q("company-brain").checked = profile.use_company_brain !== false;

    q("hero-agent-name").textContent = q("agent-name").value;
    q("hero-role").textContent = roleLabel(profile.agent_role || "ai_ceo");
    q("hero-language").textContent = languageLabel(profile.preferred_language || "roman_ur");
    q("overview-voice").textContent =
      `${profile.voice_gender === "male" ? "Male" : "Female"} · ${Number(profile.speaking_rate || 1).toFixed(2)}×`;

    renderAvatarSelection();
  }

  function applyLocal(value) {
    local = value || {};
    q("avatar-position").value = String(local.avatar_position || "right");
    if (Number.isFinite(Number(local.avatar_scale))) {
      q("avatar-scale").value = String(Math.max(20, Math.min(180, Number(local.avatar_scale))));
      q("avatar-scale-value").textContent = `${q("avatar-scale").value}%`;
    }
    const live = local.agent_enabled === true && local.emergency_stop !== true;
    q("agent-live-pill").textContent = live ? "AGENT LIVE" : "AGENT OFFLINE";
    q("agent-live-pill").classList.toggle("agent-online", live);
    q("agent-live-pill").classList.toggle("agent-offline", !live);
    q("take-offline").classList.toggle("hidden", !live);
    q("make-live").textContent = live ? "Update & Keep Live" : "Make Live";
    q("quiet-hours-enabled").checked = local.quiet_hours_enabled === true;
    q("quiet-hours-start").value = String(local.quiet_hours_start || "22:00");
    q("quiet-hours-end").value = String(local.quiet_hours_end || "07:00");
    q("mic-muted").checked = local.mic_muted === true;
    q("emergency-stop").checked = local.emergency_stop === true;

    if (local.active_avatar_id && (!profile || !profile.avatar_id)) {
      selectedAvatar = String(local.active_avatar_id);
      renderAvatarSelection();
    }

    q("overview-safety").textContent = local.emergency_stop
      ? "Emergency stop ON"
      : "Approval governed";
  }

  function applySnapshot(value) {
    snapshot = value || {};
    const online = snapshot.status === "online";
    q("connection-dot").className = `dot ${online ? "online" : snapshot.status === "error" ? "error" : ""}`;
    q("connection-text").textContent = snapshot.paired
      ? `Device ${snapshot.status || "offline"}`
      : "Device not paired";
    q("status-pill").textContent = snapshot.paired
      ? String(snapshot.status || "offline").toUpperCase()
      : "NOT PAIRED";
    q("overview-cloud").textContent = online ? "Connected" : String(snapshot.status || "Offline");
    q("overview-device").textContent = snapshot.paired ? "Paired" : "Not paired";
    q("autostart").checked = snapshot.autostart === true;
    q("pairing-zone").classList.toggle("hidden", snapshot.paired === true);
    q("disconnect-button").classList.toggle("hidden", snapshot.paired !== true);
    q("make-live").disabled = snapshot.paired !== true;
  }

  function renderBriefing(data) {
    briefing = data || {};
    const meetings = Array.isArray(briefing.meetings) ? briefing.meetings : [];
    const unread = Array.isArray(briefing.unread) ? briefing.unread : [];
    const jobs = Array.isArray(briefing.jobs) ? briefing.jobs : [];
    const approvals = Array.isArray(briefing.approvals) ? briefing.approvals : [];

    q("metric-meetings").textContent = String(meetings.length);
    q("metric-unread").textContent = String(
      unread.reduce((sum, item) => sum + Number(item.unread_count || 0), 0),
    );
    q("metric-jobs").textContent = String(jobs.length);
    q("metric-approvals").textContent = String(approvals.length);
    q("briefing-text").textContent = String(
      briefing.text || "No briefing data is currently available.",
    );

    const items = q("briefing-items");
    items.textContent = "";

    for (const item of meetings.slice(0, 4)) {
      const div = document.createElement("div");
      div.className = "briefing-item";
      div.innerHTML = `<small>MEETING · ${formatTime(item.start_at)}</small><strong>${String(item.title || "Calendar item")}</strong>`;
      items.appendChild(div);
    }

    for (const item of unread.slice(0, 3)) {
      const div = document.createElement("div");
      div.className = "briefing-item";
      div.innerHTML = `<small>UNREAD · ${Number(item.unread_count || 0)}</small><strong>${String(item.subject || "Conversation")}</strong>`;
      items.appendChild(div);
    }

    const approvalList = q("approval-list");
    approvalList.textContent = "";
    if (!approvals.length) {
      approvalList.innerHTML = '<p class="hint">No pending approval is visible in the current briefing.</p>';
    } else {
      for (const item of approvals) {
        const div = document.createElement("div");
        div.className = "approval-row";
        div.innerHTML = `<strong>${String(item.title || "Approval")}</strong><small>${String(item.risk_level || "")} · waiting for owner decision</small>`;
        approvalList.appendChild(div);
      }
    }
  }

  async function refreshBriefing() {
    if (!snapshot?.paired) return;
    const button = q("refresh-briefing");
    button.disabled = true;
    try {
      renderBriefing(await window.akCompanion.voiceBriefing());
    } catch (error) {
      q("briefing-text").textContent =
        error instanceof Error ? error.message : "Briefing is temporarily unavailable.";
    } finally {
      button.disabled = false;
    }
  }

  async function saveAll({ activate = null, hideAfter = false } = {}) {
    if (!snapshot?.paired) {
      message("Pair this Windows PC before saving cloud agent settings.", true);
      return;
    }

    const agentName = q("agent-name").value.trim();
    const wakeName = q("wake-name").value.trim();
    if (!agentName || !wakeName) {
      message("Agent name and wake name are required.", true);
      return;
    }
    if (selectedAvatar === "custom" && !local?.custom_model) {
      message("Import a custom VRM/GLB before selecting Custom Avatar.", true);
      return;
    }

    const button = q("save-all");
    button.disabled = true;
    message("Saving Executive Companion settings…");

    try {
      const cloudPayload = {
        assistant_name: agentName,
        wake_name: wakeName,
        preferred_language: q("preferred-language").value,
        use_company_brain: q("company-brain").checked,
        avatar_id: selectedAvatar,
        // Cloud schema currently keeps its historical 55% minimum. The local
        // desktop renderer supports compact 20% sizing without weakening cloud validation.
        avatar_scale: Math.max(55, Number(q("avatar-scale").value)),
        avatar_position: q("avatar-position").value,
        voice_gender: q("voice-gender").value,
        voice_name: q("voice-name").value.trim(),
        speaking_rate: Number(q("speaking-rate").value),
        personality_style: q("personality-style").value,
        movement_level: q("movement-level").value,
        agent_role: q("agent-role").value,
        greeting_style: q("greeting-style").value,
        custom_greeting: q("custom-greeting").value.trim(),
        startup_briefing: q("startup-briefing").checked,
        proactive_speech: q("proactive-speech").checked,
        activation_mode: "wake_name",
      };

      // Cloud profile is authoritative. Save it first so a server-side
      // validation failure can never leave the local avatar/settings in a
      // split-brain state while the cloud profile remains unchanged.
      const cloud = await window.akCompanion.voiceProfileUpdate(cloudPayload);
      const confirmed = await window.akCompanion.voiceProfile();

      const criticalMatches =
        String(confirmed?.assistant_name || "") === cloudPayload.assistant_name &&
        String(confirmed?.wake_name || "") === cloudPayload.wake_name &&
        String(confirmed?.avatar_id || "") === cloudPayload.avatar_id &&
        String(confirmed?.voice_gender || "") === cloudPayload.voice_gender;
      if (!criticalMatches) {
        throw new Error("Cloud profile did not round-trip the saved agent identity. Local settings were not changed.");
      }

      const localNext = await window.akCompanion.localSettingsUpdate({
        agent_enabled: activate === null ? local?.agent_enabled === true : activate === true,
        avatar_scale: Number(q("avatar-scale").value),
        avatar_position: q("avatar-position").value,
        active_avatar_id: selectedAvatar,
        quiet_hours_enabled: q("quiet-hours-enabled").checked,
        quiet_hours_start: q("quiet-hours-start").value,
        quiet_hours_end: q("quiet-hours-end").value,
        mic_muted: q("mic-muted").checked,
        emergency_stop: q("emergency-stop").checked,
      });

      applyProfile(confirmed || cloud);
      applyLocal(localNext);
      message(localNext?.agent_enabled ? "Settings verified. Executive Agent is live." : "All agent settings saved and verified.");
      if (hideAfter && localNext?.agent_enabled) {
        setTimeout(() => void window.akCompanion.hideDashboard(), 650);
      } else {
        setTimeout(() => message(""), 3000);
      }
      return true;
    } catch (error) {
      message(readableError(error), true);
      return false;
    } finally {
      button.disabled = false;
    }
  }

  q("avatar-scale").addEventListener("input", () => {
    q("avatar-scale-value").textContent = `${q("avatar-scale").value}%`;
  });

  q("agent-name").addEventListener("input", () => {
    q("hero-agent-name").textContent = q("agent-name").value || "Executive Companion";
  });
  q("agent-role").addEventListener("change", () => {
    q("hero-role").textContent = roleLabel(q("agent-role").value);
  });
  q("preferred-language").addEventListener("change", () => {
    q("hero-language").textContent = languageLabel(q("preferred-language").value);
  });

  q("save-all").addEventListener("click", () => void saveAll());
  q("make-live").addEventListener("click", () => void saveAll({ activate: true, hideAfter: true }));
  q("take-offline").addEventListener("click", async () => {
    try {
      applyLocal(await window.akCompanion.localSettingsUpdate({ agent_enabled: false }));
      message("Executive Agent is offline. Dashboard settings remain saved.");
      setTimeout(() => message(""), 3000);
    } catch (error) {
      message(readableError(error), true);
    }
  });
  q("refresh-briefing").addEventListener("click", () => void refreshBriefing());

  q("pair-button").addEventListener("click", async () => {
    const token = q("pairing-token").value.trim();
    if (!token) return;
    q("pair-button").disabled = true;
    try {
      applySnapshot(await window.akCompanion.claimPairing(token));
      q("pairing-token").value = "";
      await Promise.all([
        window.akCompanion.voiceProfile().then(applyProfile),
        window.akCompanion.localSettingsGet().then(applyLocal),
      ]);
      await refreshBriefing();
      message("Windows Companion paired securely.");
    } catch (error) {
      message(error instanceof Error ? error.message : "Pairing failed.", true);
    } finally {
      q("pair-button").disabled = false;
    }
  });

  q("disconnect-button").addEventListener("click", async () => {
    if (!confirm("Reset secure pairing for this Windows device?")) return;
    try {
      applySnapshot(await window.akCompanion.disconnect());
      message("Device pairing reset.");
    } catch (error) {
      message(error instanceof Error ? error.message : "Could not reset pairing.", true);
    }
  });

  q("autostart").addEventListener("change", async () => {
    try {
      applySnapshot(await window.akCompanion.setAutostart(q("autostart").checked));
    } catch (error) {
      message(error instanceof Error ? error.message : "Could not update Windows startup.", true);
    }
  });

  q("import-avatar").addEventListener("click", async () => {
    const button = q("import-avatar");
    button.disabled = true;
    try {
      const next = await window.akCompanion.avatarImportModel();
      applyLocal(next);
      if (next?.custom_model) {
        selectedAvatar = "custom";
        renderAvatarSelection();
        q("avatar-import-result").textContent =
          `Imported ${next.custom_model.original_name}. Save all settings to activate it.`;
      }
    } catch (error) {
      q("avatar-import-result").textContent =
        error instanceof Error ? error.message : "Avatar import failed.";
    } finally {
      button.disabled = false;
    }
  });

  q("mic-muted").addEventListener("change", async () => {
    try {
      applyLocal(await window.akCompanion.localSettingsUpdate({
        mic_muted: q("mic-muted").checked,
      }));
    } catch (error) {
      message(error instanceof Error ? error.message : "Could not change microphone state.", true);
    }
  });

  q("emergency-stop").addEventListener("change", async () => {
    try {
      applyLocal(await window.akCompanion.localSettingsUpdate({
        emergency_stop: q("emergency-stop").checked,
      }));
    } catch (error) {
      message(error instanceof Error ? error.message : "Could not change emergency state.", true);
    }
  });

  window.akCompanion.onSnapshot((next) => {
    applySnapshot(next);
    if (next?.status === "online") void refreshBriefing();
  });
  window.akCompanion.onLocalSettings((next) => applyLocal(next));

  renderAvatarCards();

  Promise.all([
    window.akCompanion.getSnapshot(),
    window.akCompanion.localSettingsGet(),
  ])
    .then(async ([status, settings]) => {
      applySnapshot(status);
      applyLocal(settings);
      if (status?.paired) {
        try {
          applyProfile(await window.akCompanion.voiceProfile());
          await refreshBriefing();
        } catch (error) {
          message(
            error instanceof Error ? error.message : "Cloud profile could not be loaded.",
            true,
          );
        }
      }
    })
    .catch((error) => {
      message(error instanceof Error ? error.message : "Dashboard initialization failed.", true);
    });
})();
