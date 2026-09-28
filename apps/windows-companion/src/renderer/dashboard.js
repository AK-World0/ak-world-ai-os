import { AVATAR_CATALOG, avatarById } from "./avatar-catalog.js";
import { HumanAvatarRuntime } from "./avatar-runtime.js";

(() => {
  if (!window.akCompanion) return;

  let snapshot = null;
  let profile = null;
  let local = null;
  let selectedAvatar = "ak_bot_blue";

  const q = (id) => document.getElementById(id);
  const navButtons = [...document.querySelectorAll(".nav-item")];
  const pages = [...document.querySelectorAll(".panel-page")];
  const dashboardAgentCanvas = q("dashboard-agent-canvas");
  const dashboardAgent = dashboardAgentCanvas
    ? new HumanAvatarRuntime(dashboardAgentCanvas, null)
    : null;
  let dashboardAgentKey = "";

  async function refreshDashboardAgent() {
    if (!dashboardAgent) return;

    const item =
      selectedAvatar !== "custom"
        ? avatarById(selectedAvatar)
        : avatarById("ak_bot_blue");

    const key = `${item.id}:${item.theme || "blue"}`;
    if (dashboardAgentKey !== key) {
      dashboardAgentKey = key;
      try {
        await dashboardAgent.loadProceduralRobot(
          item.theme || "blue",
          item.name || "AK Nova",
        );
      } catch {
        dashboardAgentKey = "";
        return;
      }
    }

    dashboardAgent.setScale(72);
    dashboardAgent.setMovement("subtle");
    dashboardAgent.setPosture("sitting");
    dashboardAgent.setState("attentive");
  }

  const pageTitles = {
    overview: "Executive overview",
    identity: "Identity & activation",
    avatars: "Appearance & desktop presence",
    voice: "Voice & language",
    role: "Role & personality",
    proactive: "Startup & proactive assistance",
    brain: "Brain & memory",
    workforce: "Agents & work",
    devices: "Devices & controls",
    governance: "Permissions & approvals",
    privacy: "Privacy & emergency",
  };

  const CLOUD_AVATARS = new Set([
    "executive_female_1", "executive_female_2", "executive_male_1",
    "executive_male_2", "casual_female_1", "casual_male_1", "custom",
  ]);

  function message(text, kind = "info") {
    const el = q("global-message");
    if (!text) {
      el.classList.add("hidden");
      el.classList.remove("error", "warning");
      el.textContent = "";
      return;
    }
    el.textContent = text;
    el.classList.remove("hidden", "error", "warning");
    if (kind === "error") el.classList.add("error");
    if (kind === "warning") el.classList.add("warning");
  }

  function readableError(error) {
    const value = error instanceof Error ? error.message : String(error || "Request failed.");
    return value.length > 520 ? `${value.slice(0, 517)}…` : value;
  }

  function nav(target) {
    navButtons.forEach((button) => button.classList.toggle("active", button.dataset.target === target));
    pages.forEach((page) => page.classList.toggle("active", page.dataset.page === target));
    q("page-title").textContent = pageTitles[target] || "Executive Companion";
  }

  navButtons.forEach((button) => button.addEventListener("click", () => nav(button.dataset.target)));
  document.querySelectorAll("[data-jump]").forEach((button) => {
    button.addEventListener("click", () => nav(button.dataset.jump));
  });

  function languageLabel(value) {
    return ({ roman_ur: "Roman Urdu", en: "English", ur: "Urdu", hi: "Hindi", zh: "Chinese" })[value] || value || "—";
  }

  function roleLabel(value) {
    return ({
      ai_ceo: "AI CEO", executive_pa: "Executive PA", work_assistant: "Work Assistant",
      sales: "Sales Agent", customer_service: "Customer Service", research: "Research",
      entertainment: "Entertainment", custom: "Custom",
    })[value] || value || "—";
  }

  function formatTime(value) {
    if (!value) return "";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return "";
    return date.toLocaleString([], { weekday: "short", hour: "2-digit", minute: "2-digit" });
  }

  function setSelect(id, value, fallback) {
    const el = q(id);
    const desired = String(value ?? "");
    const exists = [...el.options].some((option) => option.value === desired);
    el.value = exists ? desired : fallback;
  }

  function robotClass(item) {
    if (item.theme === "executive") return "robot-swatch executive";
    if (item.theme === "night") return "robot-swatch night";
    return "robot-swatch";
  }

  function renderAvatarCards() {
    const grid = q("avatar-grid");
    grid.textContent = "";
    for (const item of AVATAR_CATALOG) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "avatar-card";
      button.dataset.avatarId = item.id;
      button.innerHTML = `<span class="${robotClass(item)}"></span><strong>${item.name}</strong><small>${item.category} · ${item.outfit}</small><em>${item.description || ""}</em>`;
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
    custom.innerHTML = '<span class="robot-swatch executive"></span><strong>Custom licensed avatar</strong><small>Owner-imported VRM / GLB</small><em>Use only a properly rigged and licensed model.</em>';
    custom.addEventListener("click", () => {
      selectedAvatar = "custom";
      renderAvatarSelection();
    });
    grid.appendChild(custom);
    renderAvatarSelection();
  }

  function renderAvatarSelection() {
    document.querySelectorAll(".avatar-card").forEach((item) => item.classList.toggle("selected", item.dataset.avatarId === selectedAvatar));
    q("hero-avatar").textContent = selectedAvatar === "custom" ? "Custom Avatar" : avatarById(selectedAvatar).name;
    void refreshDashboardAgent();
  }

  function applyProfile(value) {
    profile = value || {};
    q("agent-name").value = String(profile.assistant_name || "Executive Companion");
    q("wake-name").value = String(profile.wake_name || "Astra");
    setSelect("movement-level", profile.movement_level, "normal");
    setSelect("voice-gender", profile.voice_gender, "female");
    q("voice-name").value = String(profile.voice_name || "");
    const speakingRate = Number(profile.speaking_rate || 1.0);
    setSelect("speaking-rate", speakingRate === 1 ? "1.0" : String(speakingRate), "1.0");
    setSelect("preferred-language", profile.preferred_language, "roman_ur");
    setSelect("agent-role", profile.agent_role, "ai_ceo");
    setSelect("personality-style", profile.personality_style, "adaptive");
    setSelect("greeting-style", profile.greeting_style, "assalam");
    q("custom-greeting").value = String(profile.custom_greeting || "");
    q("startup-briefing").checked = profile.startup_briefing !== false;
    q("proactive-speech").checked = profile.proactive_speech !== false;
    q("company-brain").checked = profile.use_company_brain !== false;
    q("hero-agent-name").textContent = q("agent-name").value;
    q("hero-role").textContent = roleLabel(profile.agent_role || "ai_ceo");
    q("hero-language").textContent = languageLabel(profile.preferred_language || "roman_ur");
    q("overview-voice").textContent = `${profile.voice_gender === "male" ? "Male" : "Female"} · ${Number(profile.speaking_rate || 1).toFixed(2)}×`;
  }

  function applyLocal(value) {
    local = value || {};
    q("owner-name").value = String(local.owner_name || "Boss");
    q("avatar-position").value = String(local.avatar_position || "right");
    const scale = Number(local.avatar_scale ?? 45);
    q("avatar-scale").value = String(Math.max(20, Math.min(180, Number.isFinite(scale) ? scale : 45)));
    q("avatar-scale-value").textContent = `${q("avatar-scale").value}%`;
    selectedAvatar = String(local.active_avatar_id || "ak_bot_blue");
    if (selectedAvatar !== "custom" && !AVATAR_CATALOG.some((item) => item.id === selectedAvatar)) selectedAvatar = "ak_bot_blue";
    renderAvatarSelection();

    const live = local.agent_enabled === true && local.emergency_stop !== true;
    q("agent-live-pill").textContent = live ? "AGENT LIVE" : "AGENT OFFLINE";
    q("agent-live-pill").classList.toggle("agent-online", live);
    q("agent-live-pill").classList.toggle("agent-offline", !live);
    q("take-offline").classList.toggle("hidden", !live);
    q("make-live").textContent = live ? "Apply & Keep Live" : "Make Live";
    q("quiet-hours-enabled").checked = local.quiet_hours_enabled === true;
    q("quiet-hours-start").value = String(local.quiet_hours_start || "22:00");
    q("quiet-hours-end").value = String(local.quiet_hours_end || "07:00");
    q("mic-muted").checked = local.mic_muted === true;
    q("emergency-stop").checked = local.emergency_stop === true;
    q("overview-safety").textContent = local.emergency_stop ? "Emergency stop ON" : "Approval governed";
  }

  function applySnapshot(value) {
    snapshot = value || {};
    const online = snapshot.status === "online";
    q("connection-dot").className = `status-dot ${online ? "online" : snapshot.status === "error" ? "error" : ""}`;
    q("connection-text").textContent = snapshot.paired ? `Device ${snapshot.status || "offline"}` : "Device not paired";
    q("status-pill").textContent = snapshot.paired ? String(snapshot.status || "offline").toUpperCase() : "NOT PAIRED";
    q("overview-cloud").textContent = online ? "Connected" : String(snapshot.status || "Offline");
    q("overview-device").textContent = snapshot.paired ? "Paired" : "Not paired";
    q("autostart").checked = snapshot.autostart === true;
    q("pairing-zone").classList.toggle("hidden", snapshot.paired === true);
    q("disconnect-button").classList.toggle("hidden", snapshot.paired !== true);
    q("make-live").disabled = snapshot.paired !== true;
  }

  function renderBriefing(data) {
    const briefing = data || {};
    const meetings = Array.isArray(briefing.meetings) ? briefing.meetings : [];
    const unread = Array.isArray(briefing.unread) ? briefing.unread : [];
    const jobs = Array.isArray(briefing.jobs) ? briefing.jobs : [];
    const approvals = Array.isArray(briefing.approvals) ? briefing.approvals : [];
    q("metric-meetings").textContent = String(meetings.length);
    q("metric-unread").textContent = String(unread.reduce((sum, item) => sum + Number(item.unread_count || 0), 0));
    q("metric-jobs").textContent = String(jobs.length);
    q("metric-approvals").textContent = String(approvals.length);
    q("briefing-text").textContent = String(briefing.text || "No briefing data is currently available.");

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
    try { renderBriefing(await window.akCompanion.voiceBriefing()); }
    catch (error) { q("briefing-text").textContent = readableError(error); }
    finally { button.disabled = false; }
  }

  function localPayload(overrides = {}) {
    return {
      owner_name: q("owner-name").value.trim() || "Boss",
      avatar_scale: Number(q("avatar-scale").value),
      avatar_position: q("avatar-position").value,
      active_avatar_id: selectedAvatar,
      quiet_hours_enabled: q("quiet-hours-enabled").checked,
      quiet_hours_start: q("quiet-hours-start").value,
      quiet_hours_end: q("quiet-hours-end").value,
      mic_muted: q("mic-muted").checked,
      emergency_stop: q("emergency-stop").checked,
      ...overrides,
    };
  }

  function cloudPayload() {
    const currentCloudAvatar = CLOUD_AVATARS.has(String(profile?.avatar_id || "")) ? String(profile.avatar_id) : "executive_female_1";
    const cloudAvatar = selectedAvatar === "custom" ? "custom" : currentCloudAvatar;
    const rate = Number(q("speaking-rate").value);
    return {
      assistant_name: q("agent-name").value.trim(),
      wake_name: q("wake-name").value.trim(),
      preferred_language: q("preferred-language").value,
      use_company_brain: q("company-brain").checked,
      avatar_id: cloudAvatar,
      avatar_scale: Math.max(55, Math.min(180, Number(q("avatar-scale").value) || 70)),
      avatar_position: q("avatar-position").value,
      voice_gender: q("voice-gender").value,
      voice_name: q("voice-name").value.trim().slice(0, 120),
      speaking_rate: Number.isFinite(rate) ? Math.max(0.75, Math.min(1.35, rate)) : 1.0,
      personality_style: q("personality-style").value,
      movement_level: q("movement-level").value,
      agent_role: q("agent-role").value,
      greeting_style: q("greeting-style").value,
      custom_greeting: q("custom-greeting").value.trim().slice(0, 160),
      startup_briefing: q("startup-briefing").checked,
      proactive_speech: q("proactive-speech").checked,
      activation_mode: "wake_name",
    };
  }

  function validateIdentity() {
    if (!q("agent-name").value.trim()) throw new Error("Agent name is required.");
    if (!q("wake-name").value.trim()) throw new Error("Wake name is required.");
    if (selectedAvatar === "custom" && !local?.custom_model) throw new Error("Import a custom VRM/GLB before selecting Custom Avatar.");
  }

  async function saveCloudProfile() {
    validateIdentity();
    const payload = cloudPayload();
    const saved = await window.akCompanion.voiceProfileUpdate(payload);
    const confirmed = await window.akCompanion.voiceProfile();
    if (String(confirmed?.assistant_name || "") !== payload.assistant_name || String(confirmed?.wake_name || "") !== payload.wake_name) {
      throw new Error("Cloud profile did not round-trip the saved agent identity.");
    }
    applyProfile(confirmed || saved);
    return confirmed || saved;
  }

  async function saveSettings() {
    if (!snapshot?.paired) throw new Error("Pair this Windows PC before saving cloud agent settings.");
    validateIdentity();
    const localNext = await window.akCompanion.localSettingsUpdate(localPayload({ agent_enabled: local?.agent_enabled === true }));
    applyLocal(localNext);
    await saveCloudProfile();
    return localNext;
  }

  async function makeLive() {
    if (!snapshot?.paired) throw new Error("Pair this Windows PC before making the agent live.");
    validateIdentity();
    const localNext = await window.akCompanion.localSettingsUpdate(localPayload({ agent_enabled: true, emergency_stop: false }));
    applyLocal(localNext);
    const liveState = await window.akCompanion.setAgentLive(true);
    applyLocal(liveState);
    let cloudWarning = "";
    try { await saveCloudProfile(); }
    catch (error) { cloudWarning = readableError(error); }
    if (cloudWarning) message(`Agent is live. Cloud profile needs attention: ${cloudWarning}`, "warning");
    else message("Executive Agent is live. It will greet you and listen for its wake name.");
    // Keep the Owner Control Center visible. The live agent appears beside it
    // and continues running if the owner later closes the dashboard manually.
  }

  q("avatar-scale").addEventListener("input", () => { q("avatar-scale-value").textContent = `${q("avatar-scale").value}%`; });
  q("agent-name").addEventListener("input", () => { q("hero-agent-name").textContent = q("agent-name").value || "Executive Companion"; });
  q("agent-role").addEventListener("change", () => { q("hero-role").textContent = roleLabel(q("agent-role").value); });
  q("preferred-language").addEventListener("change", () => { q("hero-language").textContent = languageLabel(q("preferred-language").value); });

  q("save-all").addEventListener("click", async () => {
    const button = q("save-all");
    button.disabled = true;
    message("Saving Executive Companion settings…");
    try { await saveSettings(); message("Settings saved and verified."); setTimeout(() => message(""), 2600); }
    catch (error) { message(readableError(error), "error"); }
    finally { button.disabled = false; }
  });

  q("make-live").addEventListener("click", async () => {
    const button = q("make-live");
    button.disabled = true;
    message("Starting desktop agent…");
    try { await makeLive(); }
    catch (error) { message(readableError(error), "error"); }
    finally { button.disabled = false; }
  });

  q("take-offline").addEventListener("click", async () => {
    const button = q("take-offline");
    button.disabled = true;
    try {
      const next = await window.akCompanion.setAgentLive(false);
      applyLocal(next);
      await new Promise((resolve) => setTimeout(resolve, 80));
      await window.akCompanion.setAgentLive(false);
      message("Executive Agent is offline. The floating desktop presence and microphone are closed.");
      setTimeout(() => message(""), 3200);
    } catch (error) { message(readableError(error), "error"); }
    finally { button.disabled = false; }
  });

  q("refresh-briefing").addEventListener("click", () => void refreshBriefing());

  q("test-voice-api").addEventListener("click", async () => {
    const result = q("voice-test-result");
    result.className = "test-result";
    result.textContent = "Checking…";
    try {
      const data = await window.akCompanion.voiceProfile();
      result.classList.add("ok");
      result.textContent = `Voice API connected · ${languageLabel(data?.preferred_language || "roman_ur")}`;
    } catch (error) {
      result.classList.add("error");
      result.textContent = readableError(error);
    }
  });

  q("test-voice").addEventListener("click", async () => {
    const result = q("voice-test-result");
    result.className = "test-result";
    result.textContent = "Generating test speech…";
    const text = q("preferred-language").value === "en"
      ? "Hello. Your Executive Companion cloud voice is working clearly."
      : "Assalam o Alaikum Boss. Aap ke Executive Companion ki real cloud voice test ho rahi hai.";
    try {
      const data = await window.akCompanion.voiceSynthesize({ text, preferred_language: q("preferred-language").value });
      if (!data?.audio_base64) throw new Error("Voice service returned no audio.");
      const audio = new Audio(`data:audio/mpeg;base64,${data.audio_base64}`);
      await audio.play();
      result.classList.add("ok");
      result.textContent = "Google Cloud voice playback passed.";
    } catch (error) {
      result.classList.add("error");
      result.textContent = readableError(error);
    }
  });

  q("pair-button").addEventListener("click", async () => {
    const token = q("pairing-token").value.trim();
    if (!token) return;
    q("pair-button").disabled = true;
    try {
      applySnapshot(await window.akCompanion.claimPairing(token));
      q("pairing-token").value = "";
      await Promise.all([window.akCompanion.voiceProfile().then(applyProfile), window.akCompanion.localSettingsGet().then(applyLocal)]);
      await refreshBriefing();
      message("Windows Companion paired securely.");
    } catch (error) { message(readableError(error), "error"); }
    finally { q("pair-button").disabled = false; }
  });

  q("disconnect-button").addEventListener("click", async () => {
    if (!confirm("Reset secure pairing for this Windows device?")) return;
    try { applySnapshot(await window.akCompanion.disconnect()); message("Device pairing reset."); }
    catch (error) { message(readableError(error), "error"); }
  });

  q("autostart").addEventListener("change", async () => {
    try { applySnapshot(await window.akCompanion.setAutostart(q("autostart").checked)); }
    catch (error) { message(readableError(error), "error"); }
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
        q("avatar-import-result").textContent = `Imported ${next.custom_model.original_name}. Save settings to use it.`;
      }
    } catch (error) { q("avatar-import-result").textContent = readableError(error); }
    finally { button.disabled = false; }
  });

  q("mic-muted").addEventListener("change", async () => {
    try { applyLocal(await window.akCompanion.localSettingsUpdate({ mic_muted: q("mic-muted").checked })); }
    catch (error) { message(readableError(error), "error"); }
  });

  q("emergency-stop").addEventListener("change", async () => {
    try {
      const checked = q("emergency-stop").checked;
      const next = await window.akCompanion.localSettingsUpdate({ emergency_stop: checked, agent_enabled: checked ? false : local?.agent_enabled === true });
      applyLocal(next);
      if (checked) await window.akCompanion.setAgentLive(false);
    } catch (error) { message(readableError(error), "error"); }
  });

  window.akCompanion.onSnapshot((next) => {
    applySnapshot(next);
    if (next?.status === "online") void refreshBriefing();
  });
  window.akCompanion.onLocalSettings((next) => applyLocal(next));

  renderAvatarCards();
  Promise.all([window.akCompanion.getSnapshot(), window.akCompanion.localSettingsGet()])
    .then(async ([status, settings]) => {
      applySnapshot(status);
      applyLocal(settings);
      if (status?.paired) {
        try { applyProfile(await window.akCompanion.voiceProfile()); }
        catch (error) { message(`Cloud profile unavailable: ${readableError(error)}`, "warning"); }
        await refreshBriefing();
      }
    })
    .catch((error) => message(readableError(error), "error"));
})();
