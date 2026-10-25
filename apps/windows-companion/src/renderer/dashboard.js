import { mountProjectConsole } from "./project-console.mjs";
import { mountWorkConsole } from "./work-console.mjs";
import { playbackRateForVoice } from "./voice-pace.mjs";
import { officeState } from "./office-state.mjs";
import { AVATAR_CATALOG, avatarById } from "./avatar-catalog.js";
import { HumanAvatarRuntime } from "./avatar-runtime.js";

(() => {
  if (!window.akCompanion) return;

  let workConsole=null;
  let snapshot = null;
  let profile = null;
  let local = null;
  let selectedAvatar = "ak_bot_blue";

  window.akCompanion.onWorkStop?.(status=>{
    message(String(status.message||""),status.status==="unconfirmed"?"error":"warning");
  });
  const q = (id) => document.getElementById(id);
  const navButtons = [...document.querySelectorAll(".nav-item")];
  const pages = [...document.querySelectorAll(".panel-page")];
  const dashboardAgentCanvas = q("dashboard-agent-canvas");
  const dashboardAgent = dashboardAgentCanvas
    ? new HumanAvatarRuntime(dashboardAgentCanvas, null)
    : null;
  if (dashboardAgent) dashboardAgent.setPresentationMode("dashboard");
  let dashboardAgentKey = "";
  let dashboardPreviewQueue = Promise.resolve();

  function selectedAvatarItem() {
    return avatarById(selectedAvatar);
  }

  function autoVoiceGender() {
    return selectedAvatarItem().voice_gender === "female" ? "female" : "male";
  }

  async function selectedModelReadyFor(item) {
    if (item.kind === "human") return true; // CC0 rigged VRMs are bundled at build time.
    if (!item.slot) return true;
    try {
      const payload = await window.akCompanion.avatarCustomPayload(item.slot);
      return Boolean(payload?.info?.sha256);
    } catch { return false; }
  }
  async function selectedModelReady() { return selectedModelReadyFor(selectedAvatarItem()); }

  function refreshDashboardAgent() {
    dashboardPreviewQueue = dashboardPreviewQueue.catch(() => {}).then(refreshDashboardAgentNow);
    return dashboardPreviewQueue;
  }

  async function refreshDashboardAgentNow() {
    if (!dashboardAgent) return;
    const item = selectedAvatarItem();

    try {
      if (item.kind === "human") {
        const payload = item.slot
          ? await window.akCompanion.avatarCustomPayload(item.slot)
          : null;
        if (payload?.info?.sha256) {
          const key = `${item.slot}:${payload.info.sha256}`;
          if (dashboardAgentKey !== key) {
            try {
              await dashboardAgent.loadCustom(payload);
              const quality = dashboardAgent.diagnostics();
              if (Number(quality.texturedMaterials || 0) < 1 || Number(quality.bones || 0) < 10 || quality.inView !== true) {
                throw new Error("Imported human needs visible textures, usable rig and camera visibility.");
              }
              dashboardAgentKey = key;
              q("avatar-import-result").textContent = `${item.name} model loaded with rig and textures. Owner must still approve visual quality.`;
            } catch (error) {
              await dashboardAgent.loadRobotAsset("godot", item.theme || "blue", "AK Nova");
              dashboardAgentKey = `voice-identity:${item.presentation}:nova`;
              q("avatar-import-result").textContent = `Imported human did not pass rig/texture checks; Nova is active with your selected voice. ${readableError(error)}`;
            }
          }
        } else {
          const key = `bundled:cc0:${item.presentation}`;
          if (dashboardAgentKey !== key) {
            try {
              await dashboardAgent.loadBundledHuman(item.presentation);
              dashboardAgentKey = key;
              q("avatar-import-result").textContent = `${item.name} CC0 3D preset loaded. Preview and approve animation quality before final release.`;
            } catch (error) {
              await dashboardAgent.loadRobotAsset("godot", item.theme || "blue", "AK Nova");
              dashboardAgentKey = "";
              q("avatar-import-result").textContent = `CC0 human preset failed: ${readableError(error)}. Nova is temporary.`;
            }
          }
        }
      } else if (item.kind === "robot_custom") {
        const payload = await window.akCompanion.avatarCustomPayload(item.slot);
        if (!payload?.info?.sha256) {
          dashboardAgent.clearModel();
          dashboardAgentKey = "";
          return;
        }
        const key = `${item.slot}:${payload.info.sha256}`;
        if (dashboardAgentKey !== key) {
          await dashboardAgent.loadCustom(payload);
          dashboardAgentKey = key;
        }
      } else {
        const key = `${item.asset || "expressive"}:${item.id}`;
        if (dashboardAgentKey !== key) {
          await dashboardAgent.loadRobotAsset(
            item.asset || "expressive",
            item.theme || "blue",
            item.name || "AK Nova",
          );
          dashboardAgentKey = key;
        }
      }

      dashboardAgent.setScale(item.kind === "human" ? 64 : 58);
      dashboardAgent.setMovement("subtle");
      dashboardAgent.setPosture(item.kind === "human" ? "standing" : "sitting");
      dashboardAgent.setState("attentive");
    } catch (error) {
      dashboardAgentKey = "";
      console.warn("AK_DASHBOARD_AGENT_PREVIEW_ERROR", readableError(error));
    }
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
    if (target === "workforce" && snapshot?.paired) {
      void workConsole?.refresh();
      void refreshBriefing();
      void refreshVerifiedWorkforce();
    }
    pages.forEach((page) => page.classList.toggle("active", page.dataset.page === target));
    q("page-title").textContent = pageTitles[target] || "Executive Companion";
    if (target === "avatars" && dashboardAgent) {
      dashboardAgent.resize();
      void refreshDashboardAgent();
    }
  }

  navButtons.forEach((button) => button.addEventListener("click", () => nav(button.dataset.target)));
  document.querySelectorAll("[data-jump]").forEach((button) => {
    button.addEventListener("click", () => nav(button.dataset.jump));
  });
  document.querySelectorAll("[data-quick-avatar]").forEach((button) => {
    button.addEventListener("click", () => {
      const id = String(button.dataset.quickAvatar || "");
      if (!AVATAR_CATALOG.some((item) => item.id === id)) return;
      selectedAvatar = id;
      renderAvatarSelection();
    });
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
    if (item.kind === "human" && item.presentation === "female") {
      return "character-icon human female";
    }
    if (item.kind === "human" && item.presentation === "male") {
      return "character-icon human male";
    }
    if (item.kind === "robot_custom") return "character-icon robot custom";
    if (item.asset === "godot") return "character-icon robot nova";
    return "character-icon robot expressive";
  }

  function syncQuickSetupFromFields() {
    const qa = q("quick-agent-name");
    const qo = q("quick-owner-name");
    const ql = q("quick-language");
    if (qa) qa.value = q("agent-name").value || "Astra";
    if (qo) qo.value = q("owner-name").value || "Boss";
    if (ql) ql.value = q("preferred-language").value || "roman_ur";
  }

  function applyAutoVoiceForSelection(preserveCustomVoice = false) {
    const gender = autoVoiceGender();
    setSelect("voice-gender", gender, gender);
    if (!preserveCustomVoice) q("voice-name").value = "";
    q("overview-voice").textContent =
      `${gender === "female" ? "Female" : "Male"} · Google Cloud HD`;
  }

  function wireQuickSetup() {
    const qa = q("quick-agent-name");
    const qo = q("quick-owner-name");
    const ql = q("quick-language");

    qa?.addEventListener("input", () => {
      q("agent-name").value = qa.value;
      q("wake-name").value = qa.value;
      q("hero-agent-name").textContent = qa.value || "Executive Companion";
    });
    qo?.addEventListener("input", () => {
      q("owner-name").value = qo.value;
    });
    ql?.addEventListener("change", () => {
      setSelect("preferred-language", ql.value, "roman_ur");
      q("hero-language").textContent = languageLabel(ql.value);
    });
  }

  async function updateModelStatusBadges() {
    for (const item of AVATAR_CATALOG.filter((entry) => entry.slot)) {
      const badge = document.querySelector(`[data-model-status="${item.slot}"]`);
      if (!badge) continue;
      try {
        const payload = await window.akCompanion.avatarCustomPayload(item.slot);
        if (payload?.info?.original_name) {
          badge.textContent = `IMPORTED · ${payload.info.original_name} · CHECK PREVIEW`;
          badge.classList.remove("ready");
        } else {
          badge.textContent = item.kind === "human" ? "CC0 HUMAN MODEL BUNDLED" : "CUSTOM MODEL REQUIRED";
          badge.classList.remove("ready");
        }
      } catch {
        badge.textContent = item.kind === "human" ? "VOICE READY · NOVA VISUAL UNTIL IMPORT" : "CUSTOM MODEL REQUIRED";
        badge.classList.remove("ready");
      }
    }
  }

  function createCharacterCard(item) {
    const shell = document.createElement("article");
    shell.className = "character-choice";

    const button = document.createElement("button");
    button.type = "button";
    button.className = "avatar-card character-select";
    button.dataset.avatarId = item.id;
    button.innerHTML = `
      <span class="character-preview-label">${item.kind === "human" ? (item.presentation === "female" ? "Female · 3D" : "Male · 3D") : "Robot · 3D"}</span>
      <strong>${item.name}</strong>
      <small>${item.category} · ${item.outfit}</small>
      <em>${item.description || ""}</em>
      ${item.slot
        ? `<b class="model-status" data-model-status="${item.slot}">CHECKING…</b>`
        : '<b class="model-status ready">READY</b>'}
    `;

    button.addEventListener("click", () => {
      selectedAvatar = item.id;
      renderAvatarSelection();
    });
    shell.appendChild(button);

    if (item.slot) {
      const importButton = document.createElement("button");
      importButton.type = "button";
      importButton.className = "avatar-import-mini";
      importButton.textContent =
        item.slot === "female" ? "Import approved female model" :
        item.slot === "male" ? "Import approved male model" :
        "Import custom robot";

      importButton.addEventListener("click", async () => {
        importButton.disabled = true;
        try {
          const next = await window.akCompanion.avatarImportModel(item.slot);
          applyLocal(next);
          selectedAvatar = item.id;
          renderAvatarSelection();
          await updateModelStatusBadges();
          q("avatar-import-result").textContent = `${item.name} model imported securely.`;
        } catch (error) {
          q("avatar-import-result").textContent = readableError(error);
        } finally {
          importButton.disabled = false;
        }
      });
      shell.appendChild(importButton);
    }

    return shell;
  }

  function renderAvatarCards() {
    const grid = q("avatar-grid");
    grid.textContent = "";

    const setup = document.createElement("section");
    setup.className = "character-setup";
    setup.innerHTML = `
      <div class="character-setup-head">
        <div>
          <p class="eyebrow">CHOOSE YOUR EXECUTIVE COMPANION</p>
          <h3>Pick the person or robot first</h3>
          <p>Choose the agent, its name, what it should call you, and the language. The selected identity is used everywhere.</p>
        </div>
        <span class="selection-rule">One identity · dashboard preview · desktop presence</span>
      </div>
      <div class="character-setup-fields">
        <label><span>Agent name / wake name</span><input id="quick-agent-name" type="text" maxlength="60" placeholder="Astra"></label>
        <label><span>What should I call you?</span><input id="quick-owner-name" type="text" maxlength="60" placeholder="Boss"></label>
        <label><span>Language</span><select id="quick-language"><option value="roman_ur">Roman Urdu</option><option value="ur">Urdu</option><option value="en">English</option></select></label>
      </div>
    `;
    grid.appendChild(setup);

    const people = document.createElement("div");
    people.className = "character-group-label";
    people.innerHTML = "<strong>People</strong><span>Realistic rigged models only — no mannequin fallback</span>";
    grid.appendChild(people);

    for (const item of AVATAR_CATALOG.filter((entry) => entry.kind === "human")) {
      grid.appendChild(createCharacterCard(item));
    }

    const robots = document.createElement("div");
    robots.className = "character-group-label";
    robots.innerHTML = "<strong>Robots</strong><span>Temporary rigged candidates plus your own approved premium robot slot</span>";
    grid.appendChild(robots);

    for (const item of AVATAR_CATALOG.filter((entry) => entry.kind !== "human")) {
      grid.appendChild(createCharacterCard(item));
    }

    wireQuickSetup();
    syncQuickSetupFromFields();
    renderAvatarSelection();
    void updateModelStatusBadges();
  }

  function renderAvatarSelection() {
    document.querySelectorAll(".avatar-card").forEach((item) => {
      item.classList.toggle("selected", item.dataset.avatarId === selectedAvatar);
    });
    q("hero-avatar").textContent = selectedAvatarItem().name;
    document.querySelectorAll("[data-quick-avatar]").forEach((button) => {
      button.classList.toggle("active", button.dataset.quickAvatar === selectedAvatar);
    });
    applyAutoVoiceForSelection();
    syncQuickSetupFromFields();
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
    q("startup-briefing").checked = profile.startup_briefing === true;
    q("proactive-speech").checked = profile.proactive_speech === true;
    q("company-brain").checked = profile.use_company_brain !== false;
    q("hero-agent-name").textContent = q("agent-name").value;
    q("hero-role").textContent = roleLabel(profile.agent_role || "ai_ceo");
    q("hero-language").textContent = languageLabel(profile.preferred_language || "roman_ur");
    q("overview-voice").textContent = `${profile.voice_gender === "male" ? "Male" : "Female"} · ${Number(profile.speaking_rate || 1).toFixed(2)}×`;
    q("wake-name").value = q("agent-name").value;
    applyAutoVoiceForSelection(true);
    syncQuickSetupFromFields();
  }

  function applyLocal(value) {
    local = value || {};
    q("owner-name").value = String(local.owner_name || "Boss");
    q("avatar-position").value = String(local.avatar_position || "right");
    const scale = Number(local.avatar_scale ?? 45);
    q("avatar-scale").value = String(Math.max(20, Math.min(180, Number.isFinite(scale) ? scale : 45)));
    q("avatar-scale-value").textContent = `${q("avatar-scale").value}%`;
    selectedAvatar = String(local.active_avatar_id || "ak_bot_blue");
    if (!AVATAR_CATALOG.some((item) => item.id === selectedAvatar)) {
      selectedAvatar = "ak_bot_blue";
    }
    renderAvatarSelection();
    syncQuickSetupFromFields();

    const live = local.agent_enabled === true && local.emergency_stop !== true;
    q("agent-live-pill").textContent = live ? "AGENT LIVE" : "AGENT OFFLINE";
    q("agent-live-pill").classList.toggle("agent-online", live);
    q("agent-live-pill").classList.toggle("agent-offline", !live);
    q("take-offline").classList.toggle("hidden", !live);
    q("make-live").textContent = live ? "Apply & Keep Live" : "Make Live";
    q("busy-status").textContent = Number(local.quiet_until || 0) > Date.now()
      ? `Proactive speech paused until ${new Date(local.quiet_until).toLocaleTimeString()}; direct wake-name commands remain available.`
      : "No temporary speech pause; scheduled quiet hours still apply.";
    q("quiet-hours-enabled").checked = local.quiet_hours_enabled === true;
    q("quiet-hours-start").value = String(local.quiet_hours_start || "22:00");
    q("quiet-hours-end").value = String(local.quiet_hours_end || "07:00");
    q("mic-muted").checked = local.mic_muted === true;
    q("emergency-stop").checked = local.emergency_stop === true;
    q("overview-safety").textContent = local.emergency_stop ? "Emergency stop ON" : "Approval governed";
  }

  function applySnapshot(value) {
    snapshot = value || {};
    q("connection-address").textContent = snapshot.apiBaseUrl || "Not configured";
    q("connection-target").value = String(snapshot.apiBaseUrl || "").includes(":8443/") ? "candidate" : "staging";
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

  q("apply-connection").addEventListener("click", async () => {
    const button = q("apply-connection"); button.disabled = true;
    q("connection-feedback").textContent = "Checking selected server and existing device access…";
    try {
      applySnapshot(await window.akCompanion.setConnection(q("connection-target").value));
      applyProfile(await window.akCompanion.voiceProfile());
      await refreshVerifiedWorkforce();
      q("connection-feedback").textContent = "Connection verified and saved. Existing pairing retained. Use Make Live when ready.";
    } catch (error) {
      q("connection-feedback").textContent = readableError(error);
    } finally { button.disabled = false; }
  });

  function renderAgentTown(agents, jobs = []) {
    const room = q("agent-town");
    if (!room) return;
    room.replaceChildren();
    if (!agents.length) {
      const note = document.createElement("p");
      note.className = "hint";
      note.textContent = "No registered specialist agents. Agent Town does not simulate workers.";
      room.append(note);
      return;
    }
    const lead = document.createElement("div"); lead.className = "town-lead";
    lead.textContent = `${q("agent-name")?.value || "Executive Companion"} · Owner-facing companion`;
    room.append(lead);
    for (const agent of agents.slice(0, 24)) {
      const desk = document.createElement("div");
      desk.className = "town-desk";
      const state = officeState(agent, jobs);
      desk.classList.add(`town-desk-${state.mode}`);
      if (state.jobId) desk.dataset.jobId = state.jobId;
      const furniture = document.createElement("span"); furniture.className = "town-furniture";
      furniture.setAttribute("aria-hidden", "true"); desk.append(furniture);
      const person = document.createElement("div");
      person.className = "town-character";
      person.setAttribute("aria-hidden", "true");
      const initials = String(agent.name || "?").trim().split(/\s+/).slice(0, 2).map(word => word.charAt(0)).join("").toUpperCase();
      person.innerHTML = '<i class="office-head"></i><i class="office-body"></i><i class="office-arm left"></i><i class="office-arm right"></i><i class="office-leg left"></i><i class="office-leg right"></i>';
      person.title = initials.slice(0, 2);
      const info = document.createElement("div");
      info.className = "town-desk-label";
      const name = document.createElement("strong");
      name.textContent = String(agent.name || "Unnamed specialist");
      const status = document.createElement("small");
      status.textContent = state.label;
      info.append(name, status);
      desk.append(person, info);
      room.append(desk);
    }
  }

  function renderVerifiedAgents(data) {
    const list = q("verified-agent-list");
    if (!list) return;
    list.replaceChildren();
    const agents = Array.isArray(data?.agents) ? data.agents : [];
    const description = q("verified-agent-status");
    if (description) description.textContent = data?.source === "verified_tenant_database"
      ? `${agents.length} agent record(s) verified in your workspace.`
      : "Live agent roster not available.";
    renderAgentTown(agents, Array.isArray(data?.jobs) ? data.jobs : []);
    for (const agent of agents) {
      const row = document.createElement("div");
      row.className = "workforce-job";
      const heading = document.createElement("div");
      heading.className = "workforce-job-heading";
      const name = document.createElement("strong");
      name.textContent = String(agent.name || "Unnamed agent");
      const state = document.createElement("span");
      state.className = "workforce-state";
      state.textContent = agent.active === false ? "Inactive" : String(agent.status || "Unknown").replaceAll("_", " ");
      heading.append(name, state);
      const details = document.createElement("div");
      details.className = "workforce-job-details";
      details.textContent = [String(agent.role || ""), String(agent.current_work || "")].filter(Boolean).join(" · ") || "No assigned work reported.";
      row.append(heading, details);
      list.append(row);
    }
  }

  async function refreshVerifiedWorkforce() {
    if (!snapshot?.paired) return;
    const label = q("verified-agent-status");
    try {
      const result = await window.akCompanion.verifiedWorkforce();
      if (result?.source !== "verified_tenant_database") throw new Error("Unverified workforce response");
      renderVerifiedAgents(result);
      renderVerifiedWorkforce(result);
    } catch (error) {
      if (label) label.textContent = "Verified agent roster unavailable: " + readableError(error);
      q("verified-agent-list")?.replaceChildren();
      const room = q("agent-town");
      if (room) {
        room.replaceChildren();
        const note = document.createElement("p"); note.className = "town-unavailable";
        note.textContent = "Office connection unavailable. Open Devices → Backend connection to verify the server, then Refresh work. No activity is being claimed.";
        room.append(note);
      }
      q("workforce-jobs")?.replaceChildren();
      if (q("workforce-status")) q("workforce-status").textContent = "Recent jobs could not be verified.";
    }
  }

  function renderVerifiedWorkforce(data) {
    const output = q("workforce-jobs");
    const status = q("workforce-status");
    if (!output || !status) return;
    output.replaceChildren();
    const jobs = Array.isArray(data?.jobs) ? data.jobs : [];
    status.textContent = jobs.length
      ? `${jobs.length} recent job(s) reported by Business OS (including completed history).`
      : "No recent jobs returned by Business OS. No specialist activity is being claimed.";
    for (const job of jobs) {
      const entry = document.createElement("div");
      entry.className = "workforce-job";
      const header = document.createElement("div");
      header.className = "workforce-job-heading";
      const identity = document.createElement("strong");
      identity.textContent = String(job.name || "Unnamed job");
      const details = document.createElement("span");
      const state = String(job.status || "unknown");
      details.className = "workforce-state";
      details.textContent = state.replaceAll("_", " ");
      header.append(identity, details);
      const progress = Number(job.progress);
      const bounded = job.progress === null || job.progress === undefined || !Number.isFinite(progress)
        ? null : Math.max(0, Math.min(100, Math.round(progress)));
      const footer = document.createElement("div");
      footer.className = "workforce-job-details";
      const progressLabel = document.createElement("span");
      progressLabel.textContent = bounded === null ? "Progress not reported" : `${bounded}% reported by worker`;
      footer.appendChild(progressLabel);
      if (job.requires_approval) {
        const approval = document.createElement("span");
        approval.textContent = "Owner approval required";
        approval.className = "workforce-approval";
        footer.appendChild(approval);
      }
      entry.append(header);
      if (bounded !== null) {
        const track = document.createElement("div");
        track.className = "workforce-progress";
        const fill = document.createElement("div");
        fill.className = "workforce-progress-fill";
        fill.style.width = `${bounded}%`;
        fill.setAttribute("role", "progressbar");
        fill.setAttribute("aria-valuemin", "0");
        fill.setAttribute("aria-valuemax", "100");
        fill.setAttribute("aria-valuenow", String(bounded));
        fill.setAttribute("aria-label", "Worker-reported job progress");
        track.appendChild(fill);
        entry.appendChild(track);
      }
      entry.appendChild(footer);
      const summary = job.result_summary;
      if (state === "completed" && summary && typeof summary === "object") {
        const evidence = Object.entries(summary).filter(([name, amount]) =>
          /^[a-z_]{2,40}$/.test(name) && Number.isSafeInteger(amount) && amount >= 0
        ).slice(0, 12);
        if (evidence.length) {
          const report = document.createElement("div");
          report.className = "workforce-result";
          for (const [name, amount] of evidence) {
            const metric = document.createElement("span");
            metric.textContent = `${name.replaceAll("_", " ")}: ${amount}`;
            report.appendChild(metric);
          }
          entry.appendChild(report);
        }
      }
      output.appendChild(entry);
    }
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
    renderVerifiedWorkforce(briefing);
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
    if (!snapshot?.paired) {
      const status = q("workforce-status");
      if (status) status.textContent = "Pair this device before loading Business OS jobs.";
      return;
    }
    const button = q("refresh-briefing");
    button.disabled = true;
    try { renderBriefing(await window.akCompanion.voiceBriefing()); }
    catch (error) {
      q("briefing-text").textContent = readableError(error);
      const status = q("workforce-status");
      if (status) status.textContent = "Could not verify job status: " + readableError(error);
      q("workforce-jobs")?.replaceChildren();
    }
    finally { button.disabled = false; }
  }

  function localPayload(overrides = {}) {
    return {
      owner_name: q("owner-name").value.trim() || "Boss",
      avatar_scale: Number(q("avatar-scale").value),
      avatar_position: q("avatar-position").value,
      active_avatar_id: selectedAvatar,
      assistant_name: q("agent-name").value.trim(),
      wake_name: q("agent-name").value.trim(),
      preferred_language: q("preferred-language").value,
      quiet_hours_enabled: q("quiet-hours-enabled").checked,
      quiet_hours_start: q("quiet-hours-start").value,
      quiet_hours_end: q("quiet-hours-end").value,
      mic_muted: q("mic-muted").checked,
      emergency_stop: q("emergency-stop").checked,
      ...overrides,
    };
  }

  function cloudPayload() {
    const currentCloudAvatar =
      CLOUD_AVATARS.has(String(profile?.avatar_id || ""))
        ? String(profile.avatar_id)
        : "executive_female_1";
    const rate = Number(q("speaking-rate").value);
    const agentName = q("agent-name").value.trim();

    return {
      assistant_name: agentName,
      wake_name: agentName,
      preferred_language: q("preferred-language").value,
      use_company_brain: q("company-brain").checked,
      avatar_id: currentCloudAvatar,
      avatar_scale: Math.max(30, Math.min(180, Number(q("avatar-scale").value) || 45)),
      avatar_position: q("avatar-position").value,
      voice_gender: autoVoiceGender(),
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
    const agentName = q("agent-name").value.trim();
    const ownerName = q("owner-name").value.trim();

    if (!agentName) throw new Error("Choose a name for your Executive Companion.");
    if (agentName.length < 2) throw new Error("Agent name must be at least 2 characters.");
    if (!ownerName) throw new Error("Tell the agent what it should call you.");

    q("wake-name").value = agentName;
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
    if (!snapshot?.paired) {
      throw new Error("Pair this Windows PC before making the agent live.");
    }

    validateIdentity();

    const pendingHumanVisual = false; // Imported model errors are shown inside each live preview.

    // Local identity and presence remain usable during a cloud profile outage.
    // A failed cloud sync must be reported, not hide the selected character.
    let cloudWarning = "";
    try { await saveCloudProfile(); }
    catch (error) { cloudWarning = readableError(error); }

    const localNext = await window.akCompanion.localSettingsUpdate(
      localPayload({ agent_enabled: true, emergency_stop: false })
    );
    applyLocal(localNext);

    const liveState = await window.akCompanion.setAgentLive(true);
    applyLocal(liveState);

    message(cloudWarning
      ? `Companion is enabled locally, but cloud voice settings could not sync: ${cloudWarning}. Cloud conversation and selected voice may be unavailable until reconnected.`
      : pendingHumanVisual
        ? "Female/Male voice identity selected. AK Nova is the temporary visual until a licensed realistic human avatar is imported. Minimize this dashboard to continue."
        : "Executive Agent is live. Minimize to start the desktop companion. After activation, listening continues when you reopen this dashboard; use microphone mute or Take offline to stop it.", cloudWarning ? "warning" : "info");
  }

  q("avatar-scale").addEventListener("input", () => { q("avatar-scale-value").textContent = `${q("avatar-scale").value}%`; });
  q("agent-name").addEventListener("input", () => {
    q("hero-agent-name").textContent = q("agent-name").value || "Executive Companion";
    q("wake-name").value = q("agent-name").value;
    if (q("quick-agent-name")) q("quick-agent-name").value = q("agent-name").value;
  });
  q("agent-role").addEventListener("change", () => { q("hero-role").textContent = roleLabel(q("agent-role").value); });
  q("preferred-language").addEventListener("change", () => {
    q("hero-language").textContent = languageLabel(q("preferred-language").value);
    if (q("quick-language")) q("quick-language").value = q("preferred-language").value;
  });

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

  q("busy-pause")?.addEventListener("click",async()=>{
    try{applyLocal(await window.akCompanion.localSettingsUpdate({quiet_until:Date.now()+30*60000}));q("busy-status").textContent="Proactive speech paused for 30 minutes; direct wake-name commands remain available.";}
    catch(error){message(readableError(error),"error");}
  });
  q("busy-resume")?.addEventListener("click",async()=>{
    try{applyLocal(await window.akCompanion.localSettingsUpdate({quiet_until:0}));q("busy-status").textContent="Temporary pause cleared; scheduled quiet hours still apply.";}
    catch(error){message(readableError(error),"error");}
  });
  q("refresh-briefing").addEventListener("click", () => void refreshBriefing());
  workConsole=mountWorkConsole(window.akCompanion,{q,paired:()=>snapshot?.paired===true,
    visible:()=>document.querySelector('.panel-page[data-page="workforce"]')?.classList.contains("active")});
  q("refresh-workforce").addEventListener("click", () => {
    void refreshBriefing();
    void refreshVerifiedWorkforce();
  });

  let guiWindows = [];
  let guiPlan = [];
  let guiPlanKey=crypto.randomUUID();
  const guiFeedback = (text) => { q("gui-feedback").textContent = text; };
  q("gui-find-windows").addEventListener("click", async () => {
    try {
      guiWindows = await window.akCompanion.guiWindows();
      const select = q("gui-window"); select.replaceChildren();
      for (const [index, target] of guiWindows.entries()) {
        const option = document.createElement("option"); option.value = String(index);
        option.textContent = `${target.app} · ${target.title}`; select.append(option);
      }
      guiFeedback(guiWindows.length ? "Choose the exact owner window for each step." : "Open a supported desktop app (Notepad, Calculator, Paint, Office, Explorer, Edge or Chrome), then find windows again.");
    } catch (error) { guiFeedback(readableError(error)); }
  });
  q("gui-browser-open").addEventListener("click",async()=>{
    const button=q("gui-browser-open");button.disabled=true;
    try{await window.akCompanion.browserOpen(q("gui-browser-url").value.trim());q("gui-find-windows").click();guiFeedback("Visible browser opened. Find/select its exact page, add steps, then request approval.");}
    catch(error){guiFeedback(readableError(error));}finally{button.disabled=false;}
  });
  q("gui-add-step").addEventListener("click", () => {
    const target = guiWindows[Number(q("gui-window").value)];
    if (!target || guiPlan.length >= 20) { guiFeedback("Choose a window; a plan supports up to twenty steps."); return; }
    const operation = q("gui-operation").value;
    let step;
    if(target.app==="browser"){
      if(!["inspect","read","fill","click","navigate"].includes(operation)){guiFeedback("Choose a Browser action, Inspect, or Read.");return;}
      const previous=[...guiPlan].reverse().find(item=>item.app==="browser"&&item.session_id===target.session_id);
      const page=previous?.operation==="navigate"?previous.url:previous?.operation==="click"?previous.after_url:previous?.page_url||target.page_url;
      step={app:"browser",session_id:target.session_id,page_url:page,operation};
      if(["read","fill","click"].includes(operation))step.selector=q("gui-control-id").value.trim();
      if(operation==="fill")step.text=q("gui-text").value;
      if(operation==="navigate")step.url=q("gui-browser-url").value.trim();
      if(operation==="click")Object.assign(step,{expected_selector:q("gui-browser-expect-selector").value.trim(),expected_text:q("gui-browser-expect-text").value,after_url:q("gui-browser-after-url").value.trim()||page});
    }else{
      if(!["inspect","focus","read","set_value","invoke"].includes(operation)||(operation==="set_value"&&target.app!=="notepad")||(operation==="invoke"&&target.app!=="calculator")){guiFeedback("Choose an action supported by this desktop app.");return;}
      step={app:target.app,pid:target.pid,operation,process_start_ms:target.process_start_ms,window_title:target.title};
      if(!["inspect","focus"].includes(operation))step.control_type=q("gui-control-type").value;
      const identifier=q("gui-control-id").value.trim();if(identifier)step.automation_id=identifier;
      if(operation==="set_value")step.text=q("gui-text").value;
    }
    guiPlanKey=crypto.randomUUID();
    guiPlan.push(step);
    const row = document.createElement("li");
    row.textContent = `${operation} · ${target.app} · ${target.title}${step.selector||step.automation_id ? " · " + (step.selector||step.automation_id) : ""}${step.app==="browser" ? " · " + step.page_url + (step.url ? " → " + step.url : "") + (step.expected_selector ? " · expect " + step.expected_selector + " = " + step.expected_text : "") : ""}${step.text !== undefined ? " · " + step.text : ""}`;
    q("gui-plan").append(row); guiFeedback("Review the plan, then request approval.");
  });
  q("gui-refresh").addEventListener("click", async () => {
    try {
      const data = await window.akCompanion.guiWorkflowHistory();
      if (!Array.isArray(data?.commands)) throw new Error("Workflow results could not be verified.");
      q("gui-results").replaceChildren();
      for (const command of data.commands) {
        const article = document.createElement("article"); article.className = "workforce-job";
        const heading = document.createElement("strong");
        heading.textContent = `${command.status} · ${command.id} · ${command.result?.completed_steps || 0} verified step receipts`;
        article.append(heading);
        for (const receipt of command.result?.receipts || []) {
          const line = document.createElement("p"); line.textContent = receipt.text || receipt.method; article.append(line);
          for (const control of receipt.controls || []) {
            const entry = document.createElement("p");
            entry.textContent = `${control.label || control.name || "Control"} · ${control.control_type || control.tag} · ${control.automation_id || (control.id ? "#"+control.id : control.name ? "[name="+JSON.stringify(control.name)+"]" : "No unique identifier")}`;
            article.append(entry);
          }
        }
        if (command.error_message) { const error = document.createElement("p"); error.textContent = command.error_message; article.append(error); }
        q("gui-results").append(article);
      }
    } catch (error) { guiFeedback(readableError(error)); }
  });
  q("gui-clear").addEventListener("click", () => { guiPlan = []; guiPlanKey=crypto.randomUUID(); q("gui-plan").replaceChildren(); });
  q("gui-request").addEventListener("click", async () => {
    const button = q("gui-request"); button.disabled = true;
    try {
      if (!guiPlan.length) throw new Error("Add a workflow step first.");
      const result = await window.akCompanion.guiWorkflowRequest({steps: guiPlan, idempotency_key: guiPlanKey});
      if (!result?.id || !result?.approval_request_id) throw new Error("No governed approval receipt returned.");
      guiFeedback(`Workflow ${result.status} · ${result.id}. Approve request ${result.approval_request_id} in Business OS. Execution has not been confirmed.`);
    } catch (error) { guiFeedback(readableError(error)); }
    finally { button.disabled = false; }
  });

  async function submitInternalWork(task) {
    const label = q("workforce-request-feedback");
    const system = q("run-system-snapshot");
    const review = q("run-evidence-review");
    if (!snapshot?.paired) {
      label.textContent = "Pair the desktop first to request a real job.";
      return;
    }
    system.disabled = true;
    review.disabled = true;
    label.textContent = "Requesting governed Business OS job…";
    try {
      const bytes = new Uint8Array(16);
      crypto.getRandomValues(bytes);
      const key = [...bytes].map((value) => value.toString(16).padStart(2, "0")).join("");
      const receipt = await window.akCompanion.internalWorkRequest({
        task, focus: "operations", idempotency_key: key,
      });
      if (!receipt?.id || !receipt?.status) throw new Error("No verified job receipt returned");
      label.textContent = `Job ${receipt.status} · ID ${receipt.id}. Refresh to see worker updates; completion is not assumed.`;
      await refreshVerifiedWorkforce();
    } catch (error) {
      label.textContent = "Job was not confirmed: " + readableError(error);
    } finally {
      system.disabled = false;
      review.disabled = false;
    }
  }

  q("run-system-snapshot").addEventListener("click", () => void submitInternalWork("system_snapshot"));
  q("run-evidence-review").addEventListener("click", () => void submitInternalWork("evidence_review"));

  // Passive refresh only while this tab is open. Polling never invents work
  // or mutates tasks; backend returns authoritative worker states.
  setInterval(() => {
    if (snapshot?.paired &&
      document.querySelector('.panel-page[data-page="workforce"]')?.classList.contains("active")) {
      void refreshVerifiedWorkforce();
    }
  }, 20000);

  const VOICE_DIAG_LABELS = Object.freeze({
    "app-session-started": "Companion app session started",
    "renderer-ready": "Desktop avatar voice renderer started",
    "mic-starting": "Requesting microphone permission and capture",
    "mic-acquired": "Windows supplied a microphone stream",
    "mic-start-timeout": "Microphone startup timed out; check Windows microphone privacy and selected input",
    "mic-ready": "Microphone permission granted and capture armed",
    "mic-failed": "Microphone permission/capture failed",
    "speech-captured": "Utterance captured as a complete WebM segment",
    "transcript-received": "Google speech recognized a phrase",
    "transcript-empty": "Google speech returned no phrase",
    "recognition-started": "Captured speech entered recognition; result pending",
    "voice-session-cancelled": "Voice attempt ended because its live session changed or was stopped",
    "preview-consumed": "Recognition preview consumed this phrase; no command was executed",
    "local-action-started": "Recognized command dispatched to the local app launcher",
    "local-action-launched": "Windows process launch acknowledged; app-window visibility is not yet verified",
    "local-action-failed": "Local app launch failed; no success was claimed",
    "wake-matched": "Chosen wake name recognized",
    "wake-missed": "Speech ignored: wake name was not recognized",
    "wake-recognition-retry": "Possible Urdu name mistranscription: checking the same audio once in English",
    "wake-retry-matched": "Alternate Google recognition recovered the chosen wake name",
    "wake-retry-unmatched": "Alternate recognition did not recover the wake name; speech remains gated",
    "action-confirmed": "Owner-requested local control acknowledged; full workflow completion is separate",
    "brain-request": "Executive Brain request sent",
    "response-filtered": "Internal-style response blocked before speaking",
    "request-failed": "Voice or reasoning request did not complete",
    "playback-failed": "Google speech playback did not complete",
    "reply-ready": "Executive Brain response passed the output check",
    "playback-started": "Speech audio playback started",
    "job-queued": "Requested internal job receipt received; completion pending",
    "job-completed": "Requested job completion verified from Business OS",
    "job-unconfirmed": "Requested job failed, stopped or completion was not verified",
  });
  let voiceDiagnosticsReading = false;
  async function refreshRecognitionPreview() {
    const output = q("voice-recognition-preview");
    if (!output) return;
    try {
      const state = await window.akCompanion.voicePreviewRead();
      output.textContent = state.status === "waiting"
        ? "Agli phrase ka intezar (60 seconds). Dashboard minimize ho gaya hai: ek command bolein; result aane par yeh khud khul jayega. Preview koi command nahi chalayega."
        : state.status === "ready"
          ? `Saved wake name: ${state.expectedName}. Google heard: “${state.phrase}”. Wake matched: ${state.wakeMatched ? "YES" : "NO"}. Is phrase se koi command nahi chalayi. Yeh preview 30 seconds mein mit jayega.`
          : "Preview off. Sirf aapke click par agli phrase yahan 30 seconds ke liye dikhayega; event history ya file mein save nahi karega.";
    } catch { output.textContent = "Recognition preview unavailable."; }
  }
  q("voice-preview-start")?.addEventListener("click", async () => {
    const state = await window.akCompanion.voicePreviewArm();
    if (state.status === "off") { q("voice-recognition-preview").textContent = "Pehle Make Live karein; mic unmuted aur Emergency Stop off hona chahiye."; return; }
    await refreshRecognitionPreview();
  });
  q("voice-preview-clear")?.addEventListener("click", async () => {
    await window.akCompanion.voicePreviewClear(); await refreshRecognitionPreview();
  });
  async function refreshVoiceDiagnostics() {
    const output = q("voice-diagnostic-list");
    if (!output || voiceDiagnosticsReading) return;
    voiceDiagnosticsReading = true;
    try {
      const events = await window.akCompanion.voiceDiagnostics();
      output.replaceChildren();
      if (!events.length) {
        output.textContent = "No voice events in this app session yet. Make Live, minimize the dashboard, and say your agent name followed by a command.";
        return;
      }
      for (const entry of events.slice(-12).reverse()) {
        const el = document.createElement("div");
        const date = new Date(entry.at);
        const session = entry.code === "app-session-started" && typeof entry.appVersion === "string" && Number.isInteger(entry.processId)
          ? ` · version ${entry.appVersion} · process ${entry.processId}` : "";
        el.textContent = `${Number.isNaN(date.getTime()) ? "" : date.toLocaleTimeString()} · ${VOICE_DIAG_LABELS[entry.code] || "Voice event"}${session}`;
        output.appendChild(el);
      }
    } catch (error) { output.textContent = readableError(error); }
    finally { voiceDiagnosticsReading = false; }
  }
  setInterval(() => {
    if (document.hidden || !document.querySelector('.panel-page[data-page="voice"]')?.classList.contains("active")) {
      const preview = q("voice-recognition-preview"); if (preview) preview.textContent = "Preview hidden.";
      return;
    }
    void refreshRecognitionPreview();
    if (!document.hidden && document.querySelector('.panel-page[data-page="voice"]')?.classList.contains("active")) void refreshVoiceDiagnostics();
  }, 2000);
  q("voice-diagnostic-refresh")?.addEventListener("click", () => void refreshVoiceDiagnostics());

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
      await saveCloudProfile();
      const data = await window.akCompanion.voiceSynthesize({ text, preferred_language: q("preferred-language").value });
      if (!data?.audio_base64) throw new Error("Voice service returned no audio.");
      const audio = new Audio(`data:audio/mpeg;base64,${data.audio_base64}`);
      audio.playbackRate = playbackRateForVoice(profile);
      audio.preservesPitch = true;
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
      const next = await window.akCompanion.avatarImportModel("robot");
      applyLocal(next);
      selectedAvatar = "ak_bot_custom";
      renderAvatarSelection();
      await updateModelStatusBadges();
      q("avatar-import-result").textContent =
        "Custom rigged robot imported. Select it and save settings.";
    } catch (error) {
      q("avatar-import-result").textContent = readableError(error);
    } finally {
      button.disabled = false;
    }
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

  window.__akDashboardAgentSmoke = async (avatarId = "ak_bot_blue") => {
    const art = document.querySelector(".os-bot");
    const banner = document.querySelector(".os-banner");
    const visible = Boolean(art && banner && art.getBoundingClientRect().width > 80 && banner.getBoundingClientRect().width > 400);
    const isHuman = avatarId === "human_female" || avatarId === "human_male";
    const item = avatarById(avatarId);
    const approved = isHuman ? await selectedModelReadyFor(item) : true;
    selectedAvatar = item.id;
    nav("avatars");
    renderAvatarSelection();
    await refreshDashboardAgent();
    const preview = dashboardAgent?.diagnostics();

    return { designVisible: visible, ownerPreviewIsIllustration: true, previewLoaded: preview?.loaded === true, rejectedMannequinBundled: false,
      approvedModelRequired: isHuman && !approved, transparentRobotVisualFallback: isHuman && !approved,
      voiceGender: item.voice_gender };
  };

  mountProjectConsole(window.akCompanion, q("companion-work-console"));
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
