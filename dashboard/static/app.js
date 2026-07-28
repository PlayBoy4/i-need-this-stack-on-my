const state = {
  currentMission: null,
  currentExecutiveCommand: null,
  executiveView: null,
  executiveEventSource: null,
  activeIncident: null,
  lastAnnouncementKey: null,
  activeSidebarPanel: "conversation",
  operationsMissionId: null,
  selectedOperationsEventId: null,
  operationsEventQueue: [],
  operationsFrameTimer: null,
};

const $ = (id) => document.getElementById(id);

function toast(message) {
  const el = $("toast");
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(window.toastTimer);
  window.toastTimer = setTimeout(() => el.classList.remove("show"), 3600);
}

function announceExecutive(message, { urgent = false, key = message } = {}) {
  if (!message || state.lastAnnouncementKey === key) return false;
  state.lastAnnouncementKey = key;
  const target = urgent ? $("urgentAnnouncement") : $("missionAnnouncement");
  const other = urgent ? $("missionAnnouncement") : $("urgentAnnouncement");
  if (other) other.textContent = "";
  if (target) target.textContent = message;
  return true;
}

async function api(path, options = {}) {
  console.debug("[FusionDeskTrace] UI request", { path, method: options.method || "GET" });
  const res = await fetch(path, {
    headers: { "content-type": "application/json" },
    ...options,
  });
  const data = await res.json();
  console.debug("[FusionDeskTrace] UI response", { path, ok: data.ok, status: res.status });
  return data;
}

function setDot(el, online) {
  el.classList.toggle("online", online);
  el.classList.toggle("offline", !online);
}

async function refresh() {
  const data = await api("/api/status");
  const online = data.server === "ok";
  setDot($("serverDot"), online);
  setDot($("stackDot"), online);
  $("serverLabel").textContent = online ? "Online" : "Offline";
  $("serverSub").textContent = data.serverModel || data.model;
  $("stackStatus").textContent = online ? "Online" : "Offline";
  $("phoneTarget").textContent = data.phoneTarget;
  $("phoneUrl").textContent = data.lanUrl || "http://your-mac-ip:4899";
  $("logBox").textContent = data.log || "No MLX log yet.";
  $("cacheCheck").className = data.modelCached ? "" : "no";
  $("launcherCheck").className = data.desktopLauncher ? "" : "no";
  $("phoneCheck").className = data.phoneReady ? "" : "no";
  if (data.flint) {
    setDot($("flintDot"), data.flint.installed);
    $("flintStatus").textContent = data.flint.installed ? "Installed" : "Ready to add";
    $("flintInstall").textContent = data.flint.installCommand;
  }
  await Promise.allSettled([loadExecutiveDashboard(), loadTradeMaster(), loadCapabilities(), loadMissions(), loadSystemHealth(), loadBugReadyAlert(), loadPresence()]);
}

async function loadTradeMaster() {
  if (!$("trademasterStats")) return;
  const data = await api("/api/trademaster/status");
  if (!data.ok) return;
  $("trademasterStats").textContent = data.stats || "No stats generated yet.";
  $("trademasterLessons").textContent = data.lessons || "No lessons generated yet.";
  $("trademasterReviews").innerHTML = (data.recentReviews || []).map((review) => `
    <div class="memory-card">
      <strong>${escapeHtml(review.name)}</strong>
      <pre>${escapeHtml(review.preview || "")}</pre>
    </div>
  `).join("") || `<p class="muted">No reviews yet.</p>`;
}

async function loadCapabilities() {
  if (!$("capabilityMatrix")) return;
  const data = await api("/api/capabilities");
  if (!data.ok) {
    $("capabilityMatrix").innerHTML = `<p class="muted">${escapeHtml(data.message || "Capability matrix unavailable.")}</p>`;
    return;
  }
  $("capabilityMatrix").innerHTML = (data.capabilities || []).map((item) => `
    <div class="capability-card">
      <span>${escapeHtml(item.status)}</span>
      <strong>${escapeHtml(item.name)}</strong>
      <p>${escapeHtml(item.purpose)}</p>
      <small>${escapeHtml((item.connectors || []).join(", "))}</small>
    </div>
  `).join("");
}

async function loadMissions() {
  if (!$("missionList") && !$("homeMissionList")) return;
  const data = await api("/api/missions");
  if (!data.ok) {
    [$("missionList"), $("homeMissionList")].filter(Boolean).forEach((target) => {
      target.innerHTML = `<p class="muted">${escapeHtml(data.message || "Missions unavailable.")}</p>`;
    });
    return;
  }
  const missions = data.missions || [];
  const missionRows = missions.map((mission) => `
    <button class="mission-row" type="button" data-mission-id="${escapeHtml(mission.id)}">
      <span>${escapeHtml(mission.current_state || mission.status || "unknown")}</span>
      <strong>${escapeHtml(mission.user_goal || mission.id)}</strong>
      <small>${escapeHtml(mission.task_count || 0)} tasks · approval ${mission.approvals_required ? "needed" : "not needed"}</small>
    </button>
  `).join("") || `<p class="muted">No saved missions yet.</p>`;
  [$("missionList"), $("homeMissionList")].filter(Boolean).forEach((target) => {
    target.innerHTML = missionRows;
  });
  document.querySelectorAll("#missionList [data-mission-id], #homeMissionList [data-mission-id]").forEach((button) => {
    button.addEventListener("click", async () => {
      const mission = await api(`/api/missions/${encodeURIComponent(button.dataset.missionId)}`);
      if (mission.ok) {
        renderMission(mission.mission);
        showView("executive");
        activateSidebarPanel("missions");
        await loadExecutiveViewByMission(button.dataset.missionId);
      }
    });
  });
}

function renderMission(mission) {
  state.currentMission = mission;
  $("missionCurrent").innerHTML = `
    <div class="metric"><span>ID</span><strong>${escapeHtml(mission.id)}</strong></div>
    <div class="metric"><span>Status</span><strong>${escapeHtml(mission.status)}</strong></div>
    <div class="metric"><span>Approval Needed</span><strong>${mission.approvals_required ? "Yes" : "No"}</strong></div>
    <div class="metric"><span>Memory Path</span><strong>${escapeHtml(mission.memory_path || "Not saved")}</strong></div>
    <p class="muted">${escapeHtml(mission.user_goal)}</p>
  `;
  $("missionTasks").innerHTML = (mission.tasks || []).map((task) => `
    <div class="mission-task">
      <div>
        <span>${escapeHtml(task.id)}</span>
        <strong>${escapeHtml(task.title)}</strong>
        <small>${escapeHtml(task.seat)} · ${escapeHtml(task.model_key)} · ${escapeHtml(task.status)} · ${escapeHtml(task.verification_status)}</small>
      </div>
      <p>${escapeHtml(task.output || "No output yet.")}</p>
    </div>
  `).join("") || `<p class="muted">No tasks found for this mission.</p>`;
}

async function loadExecutiveDashboard() {
  if (!$("executiveMetrics")) return;
  const data = await api("/api/executive");
  if (!data.ok) {
    $("executiveMetrics").innerHTML = `<p class="muted">${escapeHtml(data.message || "Executive dashboard unavailable.")}</p>`;
    return;
  }
  renderExecutiveDashboard(data);
  const lastCommandId = data.last_command?.id;
  if (lastCommandId) {
    const command = await api(`/api/executive/commands/${encodeURIComponent(lastCommandId)}`);
    if (command.ok) {
      renderExecutiveCommand(command.command);
      await loadExecutiveView(lastCommandId);
    }
  } else {
    await loadExecutiveView();
  }
}

function renderExecutiveDashboard(data) {
  const metrics = [
    ["Health", data.health == null ? "Not Connected" : `${data.health}%`],
    ["Running Jobs", data.running_jobs ?? 0],
    ["Active Missions", data.active_missions ?? 0],
    ["Completed Task Records", data.completed_tasks ?? 0],
    ["Failed Tasks", data.failed_tasks ?? 0],
    ["Cost Today", data.cost_today || "Not Connected"],
    ["Revenue Generated", data.revenue_generated || "Not Connected"],
    ["Active Runtime Agents", data.active_agents ?? 0],
    ["Registered Seats", data.registered_seats ?? data.registered_agents ?? 0],
  ];
  $("executiveMetrics").innerHTML = metrics.map(([label, value]) => `
    <div class="executive-card">
      <span>${escapeHtml(label)}</span>
      <strong>${escapeHtml(value)}</strong>
    </div>
  `).join("");
  $("ceoLoop").innerHTML = (data.ceo_loop || []).map((step, index) => `
    <div class="loop-step">
      <span>${index + 1}</span>
      <strong>
${escapeHtml(step)}</strong>
    </div>
  `).join("");
  renderExecutiveCommand(data.last_command);
  if (data.agent_status_note) {
    $("executiveMetrics").insertAdjacentHTML(
      "beforeend",
      `<div class="executive-card wide-note"><span>Agent Runtime</span><strong>${escapeHtml(data.agent_status_note)}</strong></div>`
    );
  }
  $("executiveCommands").innerHTML = (data.commands || []).slice(0, 5).map((command) => `
    <button class="mission-row executive-command-row" type="button" data-command-id="${escapeHtml(command.id)}">
      <span>${escapeHtml(command.status || "unknown")}</span>
      <strong>${escapeHtml(command.user_goal || command.id)}</strong>
      <small>${escapeHtml(command.task_count || 0)} tasks · approval ${command.approvals_required ? "needed" : "not needed"}</small>
    </button>
  `).join("") || `<p class="muted">No executive commands yet.</p>`;
  document.querySelectorAll(".executive-command-row").forEach((button) => {
    button.addEventListener("click", async () => {
      const command = await api(`/api/executive/commands/${encodeURIComponent(button.dataset.commandId)}`);
      if (command.ok) {
        renderExecutiveCommand(command.command);
        await loadExecutiveView(button.dataset.commandId);
      }
    });
  });
}

function renderExecutiveCommand(command) {
  if (!command) {
    $("executiveCurrent").innerHTML = `<p class="muted">No executive command loaded.</p>`;
    return;
  }
  state.currentExecutiveCommand = command;
  const missionId = command.mission_id || command.mission?.id || "Not Connected";
  $("executiveCurrent").innerHTML = `
    <div class="mission-reference">
      <span>Command ${escapeHtml(command.id)}</span>
      <strong>Mission ${escapeHtml(missionId)}</strong>
      <small>${escapeHtml(command.report || command.user_goal || "")}</small>
    </div>
  `;
  renderWorkspaceResult(command);
}

function renderWorkspaceResult(command) {
  if (!$("workspaceResult")) return;
  const mission = command?.mission || {};
  const proof = mission.proof || {};
  const execution = mission.execution || {};
  $("workspaceResult").innerHTML = `
    <div class="proof-grid">
      <div class="metric"><span>Execution Path</span><strong>Executive Command Center → Mission Runtime → RuntimeDispatcher → Judge → Memory</strong></div>
      <div class="metric"><span>Runtime Dispatcher</span><strong>${escapeHtml(proof.runtime_dispatcher_used || "Not recorded")}</strong></div>
      <div class="metric"><span>Judge Model</span><strong>${escapeHtml(execution.judge_model_used || proof.judge_model_used || "Not recorded")}</strong></div>
      <div class="metric"><span>Memory</span><strong>${escapeHtml(proof.memory_save_path || mission.memory_path || "Not saved")}</strong></div>
    </div>
    <pre class="result-proof">${escapeHtml(mission.final_answer || command.report || "No verified result recorded.")}</pre>
  `;
}

async function loadExecutiveView(commandId = null) {
  const query = commandId ? `?command_id=${encodeURIComponent(commandId)}` : "";
  const data = await api(`/api/executive/view${query}`);
  if (!data.ok) return;
  renderExecutiveView(data.executive || {});
  startExecutiveEventStream(commandId, data.mission_id || null);
}

async function loadExecutiveViewByMission(missionId) {
  const data = await api(`/api/executive/view?mission_id=${encodeURIComponent(missionId)}`);
  if (!data.ok) return;
  renderExecutiveView(data.executive || {});
  startExecutiveEventStream(null, missionId);
}

function startExecutiveEventStream(commandId, missionId, { fromBeginning = false } = {}) {
  if (!window.EventSource) return;
  if (state.executiveEventSource) state.executiveEventSource.close();
  const parameters = new URLSearchParams();
  if (commandId) parameters.set("command_id", commandId);
  else if (missionId) parameters.set("mission_id", missionId);
  const timeline = state.executiveView?.timeline || [];
  const lastEventId = timeline[timeline.length - 1]?.event_id;
  if (lastEventId && !fromBeginning) parameters.set("last_event_id", lastEventId);
  const query = parameters.toString();
  const source = new EventSource(`/api/executive/events${query ? `?${query}` : ""}`);
  state.executiveEventSource = source;
  source.addEventListener("executive.event", (event) => {
    try {
      const timelineEvent = JSON.parse(event.data);
      mergeExecutiveTimelineEvent(timelineEvent);
      queueOperationsEvent(timelineEvent);
    } catch (error) {
      console.warn("[FusionDeskTrace] invalid Executive event", error);
    }
  });
  source.addEventListener("executive.snapshot", (event) => {
    try {
      renderExecutiveView(JSON.parse(event.data), { operationsFromStream: true });
    } finally {
      source.close();
      if (state.executiveEventSource === source) state.executiveEventSource = null;
    }
  });
  source.onerror = () => {
    source.close();
    if (state.executiveEventSource === source) state.executiveEventSource = null;
  };
}

function mergeExecutiveTimelineEvent(event) {
  if (!event?.event_id) return false;
  const executive = state.executiveView || {};
  const timeline = [...(executive.timeline || [])];
  const existingIndex = timeline.findIndex((item) => item.event_id === event.event_id);
  if (existingIndex >= 0 && JSON.stringify(timeline[existingIndex]) === JSON.stringify(event)) return false;
  if (existingIndex >= 0) timeline[existingIndex] = event;
  else timeline.push(event);
  const updated = { ...executive, timeline };
  if (event.source_event === "mission.state.changed" && event.status) {
    updated.mission_state = event.status;
  }
  state.executiveView = updated;
  renderMissionTimeline(timeline);
  renderRecentActivity(timeline);
  renderAlphaMission(updated);
  renderArtifacts(updated);
  return true;
}

function renderExecutiveView(executive, { operationsFromStream = false } = {}) {
  const missionId = executive.current_mission?.id || null;
  if (state.operationsMissionId !== missionId) {
    state.operationsMissionId = missionId;
    state.selectedOperationsEventId = null;
    state.operationsEventQueue = [];
    clearTimeout(state.operationsFrameTimer);
    state.operationsFrameTimer = null;
  }
  state.executiveView = executive;
  const mission = executive.current_mission || {};
  const health = executive.system_health || {};
  const model = executive.model_truth || {};
  $("executiveHeaderMission").textContent = mission.user_goal || "No current mission.";
  $("executiveHeaderState").textContent = executive.mission_state || "Idle";
  $("executiveHeaderHealth").textContent = health.ok === true ? "Healthy" : health.ok === false ? "Degraded" : "Unknown";
  $("executiveHeaderModel").textContent = model.actual_model
    ? `${model.requested_model || "not recorded"} → ${model.selected_model || "not recorded"} → ${model.actual_model}`
    : model.status === "NOT_RECORDED" ? "Requested: not recorded → selected: not recorded → actual: not recorded" : "Not used";
  $("executiveHeaderFallback").textContent = model.actual_model
    ? model.fallback
      ? `Used · ${model.fallback_reason || "reason not recorded"}`
      : "Not used"
    : model.status === "NOT_RECORDED" ? `Unknown · ${model.fallback_reason}` : "Not applicable";
  $("executiveHeaderVerification").textContent = executive.verification_state || "Unknown";
  renderAlphaMission(executive);
  announceExecutiveViewState(executive);
  renderMissionTimeline(executive.timeline || []);
  renderExecutionPlan(executive.execution_plan || {});
  if (operationsFromStream) renderExecutiveOperations(executive.timeline || []);
  renderResearchOffice(executive.research_office || {});
  renderCapabilityOffice(executive.capability_office || {});
  renderRecommendationPanel(executive.recommendations || []);
  renderEngineeringOffice(executive.engineering_office || {});
  renderMissionProgress(executive.runtime_activity || []);
  renderArtifacts(executive);
  renderContextPanel(executive);
}

function renderExecutionPlan(plan) {
  if (!$("operationsPlan")) return;
  const stages = Array.isArray(plan.stages) ? plan.stages : [];
  if (!plan.mission_type && !stages.length) {
    $("operationsPlan").innerHTML = `<p class="muted">No persisted ExecutionPlan recorded.</p>`;
    return;
  }
  const completed = new Set(plan.completed_stage_ids || []);
  const currentStageId = plan.current_stage?.stage_id || "";
  $("operationsPlan").innerHTML = `
    <div><span>Mission type</span><strong>${escapeHtml(plan.mission_type || "Not recorded")}</strong></div>
    <div><span>Strategy</span><strong>${escapeHtml(plan.strategy || "Not recorded")}</strong></div>
    <div><span>Current stage</span><strong>${escapeHtml(plan.current_stage?.name || "None")}</strong></div>
    <div><span>Completed</span><strong>${escapeHtml(String(completed.size))} / ${escapeHtml(String(stages.length))}</strong></div>
    <ol class="operations-plan-stages">
      ${stages.map((stage) => `
        <li data-state="${completed.has(stage.stage_id) ? "completed" : stage.stage_id === currentStageId ? "current" : "remaining"}">
          <span>${escapeHtml(stage.name || "Unnamed stage")}</span>
          <small>${escapeHtml(stage.capability_id || "Capability not recorded")}</small>
        </li>
      `).join("")}
    </ol>
  `;
}

function renderAlphaMission(executive) {
  const mission = executive.current_mission || {};
  const timeline = executive.timeline || [];
  const blockers = executive.blockers || [];
  const memory = executive.memory_activity || [];
  const stateLabel = String(executive.mission_state || "idle");
  const normalizedState = stateLabel.toUpperCase();
  const latestEvent = timeline[timeline.length - 1] || {};
  const evidenceReferences = new Set(
    timeline.map((event) => event.evidence_reference).filter(Boolean),
  );
  memory.forEach((record) => {
    const reference = record.path || record.record_id;
    if (reference) evidenceReferences.add(reference);
  });
  const approvalWaiting = normalizedState.includes("APPROVAL") || normalizedState.includes("WAITING");
  const latestMemory = memory[memory.length - 1] || {};

  $("alphaMissionObjective").textContent = mission.user_goal || "Ready for executive intent";
  $("alphaMissionState").textContent = stateLabel.replace(/_/g, " ");
  $("alphaMissionState").dataset.state = normalizedState.toLowerCase();
  $("alphaMissionPhase").textContent = latestEvent.phase || phaseForMissionState(normalizedState);
  $("alphaActiveOffice").textContent = officeForPhase(latestEvent.phase || normalizedState);
  $("alphaAttention").textContent = approvalWaiting
    ? "Approval required"
    : blockers.length
      ? `${blockers.length} blocker${blockers.length === 1 ? "" : "s"}`
      : "None";
  $("alphaEvidenceCount").textContent = `${evidenceReferences.size} record${evidenceReferences.size === 1 ? "" : "s"}`;
  $("alphaFlintState").textContent = latestMemory.source_event
    ? latestMemory.source_event.replace(/\./g, " ")
    : mission.memory_reference
      ? "Mission memory saved"
      : "No trusted memory recorded";
  $("alphaFlintReference").textContent = latestMemory.path || latestMemory.record_id || mission.memory_reference || "No evidence reference.";

  const presence = alphaPresenceForMission(executive);
  setAlphaPresence(presence.label, presence.message, presence.tone, presence.source);
}

function phaseForMissionState(stateLabel) {
  if (stateLabel.includes("RESOLVING")) return "Capability resolution";
  if (stateLabel.includes("EXECUT")) return "Execution";
  if (stateLabel.includes("VERIFY")) return "Verification";
  if (stateLabel.includes("COMPLETE")) return "Result";
  if (stateLabel.includes("WAIT") || stateLabel.includes("APPROVAL")) return "Decision";
  if (stateLabel.includes("PLAN")) return "Planning";
  return "Ready";
}

function officeForPhase(phase) {
  const value = String(phase || "").toLowerCase();
  if (value.includes("research")) return "Research";
  if (value.includes("capabil")) return "Capability";
  if (value.includes("engineer") || value.includes("execution")) return "Engineering";
  if (value.includes("memory") || value.includes("flint")) return "Flint";
  if (value.includes("verif") || value.includes("judge")) return "Verification";
  return "Executive";
}

function alphaPresenceForMission(executive) {
  const projection = executive.executive_presence || {};

  if (projection.executive_state) {
    return {
      label: projection.executive_state,
      message: projection.message || "Executive presence available.",
      tone: String(projection.executive_state).toLowerCase(),
      source: projection.source || "Executive Presence projection",
    };
  }
  const mission = executive.current_mission || {};
  const stateLabel = String(executive.mission_state || "idle").toUpperCase();
  const verification = String(executive.verification_state || "unknown").toUpperCase();
  const objective = mission.user_goal || "executive intent";
  if (stateLabel.includes("WAIT") || stateLabel.includes("APPROVAL") || (executive.blockers || []).length) {
    return { label: "Waiting", message: `A decision or dependency is required for ${objective}.`, tone: "waiting", source: "Executive View blocker or approval state" };
  }
  if (stateLabel.includes("FAIL") || verification === "FAILED") {
    return { label: "Failed", message: `Execution stopped. Failure evidence is available for ${objective}.`, tone: "failed", source: "Executive View failure state" };
  }
  if (stateLabel.includes("COMPLETE") && verification === "VERIFIED") {
    return { label: "Completed", message: "The verified result is ready.", tone: "completed", source: "Verified Executive response" };
  }
  if (["CREATED", "PLANNING", "RESOLVING_CAPABILITIES", "RECOVERING"].includes(stateLabel)) {
    return { label: "Thinking", message: `Interpreting and planning ${objective}.`, tone: "thinking", source: "Persisted mission lifecycle state" };
  }
  if (["EXECUTING", "VERIFYING"].includes(stateLabel)) {
    return { label: "Executing", message: stateLabel === "VERIFYING" ? "Checking execution evidence." : "Executing the selected capability path.", tone: "executing", source: "Persisted mission lifecycle state" };
  }
  return { label: "Idle", message: "Ready for executive intent.", tone: "idle", source: "Canonical command surface ready" };
}

function announceExecutiveViewState(executive) {
  const mission = executive.current_mission || {};
  const presence = executive.executive_presence || {};
  const missionId = mission.id || executive.mission_id || "no-mission";

  if (presence.executive_state) {
    const key = `${missionId}:${presence.executive_state}`;

    switch (presence.executive_state) {
      case "WAITING":
        announceExecutive(
          presence.message || "Waiting for executive input.",
          { urgent: true, key },
        );
        return;

      case "ERROR":
        announceExecutive(
          presence.message || "Execution encountered an error.",
          { urgent: true, key },
        );
        return;

      case "COMPLETE":
        announceExecutive(
          presence.message || "Mission complete.",
          { key },
        );
        return;

      case "EXECUTING":
      case "PLANNING":
      case "VERIFYING":
        announceExecutive(
          presence.message || `Fusion is ${presence.executive_state.toLowerCase()}.`,
          { key },
        );
        return;
    }
  }

  // Existing mission_state implementation remains as fallback.
  const missionState = String(executive.mission_state || "idle").toUpperCase();
  const verificationState = String(executive.verification_state || "unknown").toUpperCase();
  const key = `${missionId}:${missionState}:${verificationState}`;
  if (missionState.includes("APPROVAL") || missionState.includes("WAITING")) {
    announceExecutive(
      `Approval required. ${mission.user_goal || "The current mission is waiting for a human decision."}`,
      { urgent: true, key },
    );
    return;
  }
  if (missionState.includes("FAIL") || verificationState === "FAILED") {
    announceExecutive(
      `Mission failed. ${mission.user_goal || "Failure evidence is available in the current mission result."}`,
      { urgent: true, key },
    );
    return;
  }
  if (missionState.includes("COMPLETE") && verificationState === "VERIFIED") {
    announceExecutive("Mission completed and verification passed.", { key });
    return;
  }
  const announcedStates = new Set(["CREATED", "PLANNING", "RESOLVING_CAPABILITIES", "EXECUTING", "VERIFYING"]);
  if (announcedStates.has(missionState)) {
    announceExecutive(`Mission status: ${missionState.toLowerCase().replace(/_/g, " ")}.`, { key });
  }
}

function renderMissionTimeline(events) {
  if (!$("missionStream")) return;
  $("missionStream").innerHTML = events.map((event) => `
    <button type="button" class="stream-row ${streamClass(event.status)}" data-event-id="${escapeHtml(event.event_id || "")}" data-node-id="${escapeHtml(operationsNodeForEvent(event) || "")}" aria-pressed="${event.event_id === state.selectedOperationsEventId}">
      <span>${escapeHtml(event.phase || "Executive")}</span>
      <strong>${escapeHtml(event.source_event || "runtime.event")}</strong>
      <small>
        ${escapeHtml(formatEventTime(event.timestamp))} · ${escapeHtml(event.status || "RECORDED")}
        · evidence ${escapeHtml(event.evidence_reference || "not recorded")}
        · source ${escapeHtml(event.source || "not recorded")}
        ${event.message ? `<br>${escapeHtml(event.message)}` : ""}
      </small>
    </button>
  `).join("") || `<p class="muted">No persisted mission events recorded.</p>`;
  $("missionStream").querySelectorAll("[data-event-id]").forEach((row) => {
    row.addEventListener("click", () => selectOperationsEvent(row.dataset.eventId));
  });
}

const OPERATIONS_NODE_LABELS = {
  executive: "Executive",
  planner: "Planner",
  "capability-resolver": "Capability Resolver",
  "repository-analysis": "Repository Analysis",
  "runtime-dispatcher": "Runtime Dispatcher",
  "worker-model": "Worker Model",
  judge: "Judge",
  verification: "Verification",
  "mission-memory": "Mission Memory",
  flint: "Flint",
};

const OPERATIONS_NODE_ORDER = Object.keys(OPERATIONS_NODE_LABELS);

function operationsNodeForEvent(event) {
  const sourceEvent = String(event?.source_event || event?.type || "");
  const capabilityId = String(event?.capability_id || "");
  if (sourceEvent.startsWith("execution.plan.")) return "planner";
  if (sourceEvent.startsWith("execution.stage.")) {
    if (String(event?.execution_stage || "").startsWith("repository.")) return "repository-analysis";
    if (String(event?.execution_stage || "") === "judge") return "judge";
    return "runtime-dispatcher";
  }
  if (sourceEvent === "mission.completed") return "executive";
  if (sourceEvent === "memory.indexed" || sourceEvent.startsWith("flint.")) return "flint";
  if (sourceEvent === "memory.saved" || sourceEvent === "memory.recalled") return "mission-memory";
  if (sourceEvent.startsWith("verification.")) return "verification";
  if (sourceEvent.startsWith("judge.") || capabilityId === "judge.verify") return "judge";
  if (
    sourceEvent.startsWith("provider.")
    || sourceEvent.startsWith("model.")
    || sourceEvent === "runtime.called"
    || sourceEvent === "seat.assigned"
    || sourceEvent === "execution.completed"
  ) return "worker-model";
  if (
    sourceEvent.startsWith("dispatch.")
    || sourceEvent === "execution.started"
    || sourceEvent === "step.started"
    || sourceEvent === "step.completed"
  ) return "runtime-dispatcher";
  if (sourceEvent.startsWith("repository.")) return "repository-analysis";
  if (
    sourceEvent.startsWith("capability.")
    || sourceEvent.startsWith("mission.requirements.")
    || sourceEvent === "mission.compilation.validated"
  ) return "capability-resolver";
  if (sourceEvent.startsWith("planner.") || sourceEvent === "workflow.generated") return "planner";
  if (
    sourceEvent.startsWith("command.")
    || sourceEvent.startsWith("mission.")
    || sourceEvent.startsWith("reality_context.")
    || sourceEvent === "response.ready"
  ) return "executive";
  return null;
}

function operationsNodeState(event) {
  if (!event) return "idle";
  const status = String(event.status || "").toUpperCase();
  const sourceEvent = String(event.source_event || "");
  if (status.includes("FAIL") || status.includes("ERROR") || status.includes("UNVERIFIABLE")) return "failed";
  if (status.includes("WAIT") || status.includes("APPROVAL") || status.includes("BLOCK")) return "waiting";
  if (
    status.includes("VERIFIED")
    || status.includes("COMPLETE")
    || status.includes("SUCCESS")
    || sourceEvent.endsWith(".passed")
    || sourceEvent.endsWith(".completed")
    || sourceEvent === "memory.indexed"
  ) return "verified";
  if (
    status.includes("ACTIVE")
    || status.includes("RUNNING")
    || status.includes("EXECUT")
    || status.includes("VERIFY")
    || sourceEvent.endsWith(".started")
    || sourceEvent.endsWith(".selected")
    || sourceEvent.endsWith(".ready")
  ) return "running";
  return "idle";
}

function operationsEdgeForNode(nodeId, event) {
  if (nodeId === "executive" && event?.source_event === "mission.completed") return "flint:executive";
  const index = OPERATIONS_NODE_ORDER.indexOf(nodeId);
  return index > 0 ? `${OPERATIONS_NODE_ORDER[index - 1]}:${nodeId}` : null;
}

function renderExecutiveOperations(events, activeEvent = null, { progressive = false } = {}) {
  if (!$("operationsGraph")) return;
  const activeIndex = activeEvent
    ? events.findIndex((event) => event.event_id === activeEvent.event_id)
    : -1;
  const visibleEvents = progressive && activeIndex >= 0 ? events.slice(0, activeIndex + 1) : events;
  const latestByNode = new Map();
  visibleEvents.forEach((event) => {
    const nodeId = operationsNodeForEvent(event);
    if (nodeId) latestByNode.set(nodeId, event);
  });
  const selectedEvent = activeEvent
    || events.find((event) => event.event_id === state.selectedOperationsEventId)
    || [...events].reverse().find((event) => operationsNodeForEvent(event));
  if (selectedEvent?.event_id) state.selectedOperationsEventId = selectedEvent.event_id;
  const selectedNodeId = operationsNodeForEvent(selectedEvent);

  document.querySelectorAll(".operations-node").forEach((node) => {
    const latestEvent = latestByNode.get(node.dataset.nodeId);
    const nodeState = operationsNodeState(latestEvent);
    node.dataset.state = nodeState;
    node.classList.toggle("selected", node.dataset.nodeId === selectedNodeId);
    node.setAttribute("aria-pressed", String(node.dataset.nodeId === selectedNodeId));
    node.setAttribute("aria-label", `${OPERATIONS_NODE_LABELS[node.dataset.nodeId]}, ${nodeState}`);
    const status = node.querySelector("small");
    if (status) status.textContent = nodeState[0].toUpperCase() + nodeState.slice(1);
  });

  document.querySelectorAll(".operations-edge").forEach((edge) => edge.classList.remove("active"));
  const activeEdge = operationsEdgeForNode(selectedNodeId, selectedEvent);
  if (activeEdge) {
    const edge = document.querySelector(`.operations-edge[data-edge="${CSS.escape(activeEdge)}"]`);
    if (edge) {
      edge.classList.remove("active");
      void edge.getBoundingClientRect();
      edge.classList.add("active");
    }
  }
  renderOperationsInspector(selectedEvent);
  syncOperationsTimelineSelection();
  requestAnimationFrame(positionOperationsEdges);
  const terminal = String(state.executiveView?.mission_state || "").toUpperCase();
  if ($("operationsReplayBtn")) $("operationsReplayBtn").hidden = !terminal.includes("COMPLET");
}

function queueOperationsEvent(event) {
  state.operationsEventQueue.push(event);
  if (state.operationsFrameTimer) return;
  const advance = () => {
    const nextEvent = state.operationsEventQueue.shift();
    if (!nextEvent) {
      state.operationsFrameTimer = null;
      renderExecutiveOperations(state.executiveView?.timeline || []);
      if ($("operationsReplayBtn")) $("operationsReplayBtn").disabled = false;
      return;
    }
    renderExecutiveOperations(state.executiveView?.timeline || [], nextEvent, { progressive: true });
    state.operationsFrameTimer = window.setTimeout(advance, 72);
  };
  advance();
}

function selectOperationsEvent(eventId, { scrollTimeline = false } = {}) {
  const events = state.executiveView?.timeline || [];
  const event = events.find((item) => item.event_id === eventId);
  if (!event) return;
  state.selectedOperationsEventId = eventId;
  renderExecutiveOperations(events, event);
  if (scrollTimeline) {
    document.querySelector(`.stream-row[data-event-id="${CSS.escape(eventId)}"]`)?.scrollIntoView({
      block: "nearest",
      behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth",
    });
  }
}

function syncOperationsTimelineSelection() {
  document.querySelectorAll(".stream-row[data-event-id]").forEach((row) => {
    const selected = row.dataset.eventId === state.selectedOperationsEventId;
    row.classList.toggle("selected", selected);
    row.setAttribute("aria-pressed", String(selected));
  });
}

function renderOperationsInspector(event) {
  if (!$("operationsInspector")) return;
  if (!event) {
    $("operationsInspector").innerHTML = `
      <span class="context-label">Selected component</span>
      <h3>No runtime event selected</h3>
      <p class="muted">Select a component or timeline event to inspect recorded event fields.</p>
    `;
    return;
  }
  const nodeId = operationsNodeForEvent(event);
  const fields = [
    ["Latest event", event.source_event],
    ["Timestamp", event.timestamp],
    ["Provider", event.provider],
    ["Model", event.model || event.actual_model || event.selected_model],
    ["Seat", event.seat],
    ["Latency", event.latency_ms == null ? null : `${event.latency_ms} ms`],
    ["Tokens", event.tokens || event.token_usage],
    ["Verification", event.verification || event.verification_state || (String(event.source_event || "").startsWith("verification.") ? event.status : null)],
    ["Repository evidence", String(event.source_event || "").startsWith("repository.") ? event.evidence_reference : null],
  ].filter(([, value]) => value !== null && value !== undefined && value !== "");
  $("operationsInspector").innerHTML = `
    <span class="context-label">Selected component</span>
    <h3>${escapeHtml(OPERATIONS_NODE_LABELS[nodeId] || event.phase || "Runtime event")}</h3>
    <div class="operations-event-fields">
      ${fields.map(([label, value]) => `
        <div><span>${escapeHtml(label)}</span><strong>${escapeHtml(typeof value === "object" ? JSON.stringify(value) : value)}</strong></div>
      `).join("")}
    </div>
    ${event.message ? `<p>${escapeHtml(event.message)}</p>` : ""}
  `;
}

function positionOperationsEdges() {
  const graph = $("operationsGraph");
  const svg = $("operationsEdges");
  if (!graph || !svg) return;
  const graphRect = graph.getBoundingClientRect();
  if (!graphRect.width || !graphRect.height) return;
  svg.setAttribute("viewBox", `0 0 ${graphRect.width} ${graphRect.height}`);
  svg.setAttribute("width", graphRect.width);
  svg.setAttribute("height", graphRect.height);
  svg.querySelectorAll("[data-edge]").forEach((path) => {
    const [fromId, toId] = path.dataset.edge.split(":");
    const from = graph.querySelector(`[data-node-id="${CSS.escape(fromId)}"]`);
    const to = graph.querySelector(`[data-node-id="${CSS.escape(toId)}"]`);
    if (!from || !to) return;
    const fromRect = from.getBoundingClientRect();
    const toRect = to.getBoundingClientRect();
    const x1 = fromRect.left - graphRect.left + fromRect.width / 2;
    const y1 = fromRect.top - graphRect.top + fromRect.height / 2;
    const x2 = toRect.left - graphRect.left + toRect.width / 2;
    const y2 = toRect.top - graphRect.top + toRect.height / 2;
    const bend = Math.max(24, Math.abs(x2 - x1) * 0.4);
    path.setAttribute("d", `M ${x1} ${y1} C ${x1 + Math.sign(x2 - x1 || 1) * bend} ${y1}, ${x2 - Math.sign(x2 - x1 || 1) * bend} ${y2}, ${x2} ${y2}`);
  });
}

function renderMissionProgress(steps) {
  if (!$("missionProgressList")) return;
  $("missionProgressList").innerHTML = steps.map((step, index) => `
    <div class="progress-step ${streamClass(step.status)}">
      <span>${index + 1}</span>
      <div>
        <strong>${escapeHtml(step.capability_id || step.step_type || "Runtime step")}</strong>
        <small>${escapeHtml(step.runtime || "runtime not recorded")} · ${escapeHtml(step.status || "unknown")} · verification ${escapeHtml(step.verification_state || "not recorded")}</small>
      </div>
    </div>
  `).join("") || `<p class="muted">No runtime steps recorded.</p>`;
  renderContextMissionProgress(steps);
}

function renderContextMissionProgress(steps) {
  if (!$("contextMissionProgress")) return;
  const total = steps.length;
  const finished = steps.filter((step) => {
    const status = String(step.verification_state || step.status || "").toUpperCase();
    return status.includes("VERIFIED") || status.includes("COMPLETE") || status.includes("SUCCESS");
  }).length;
  const percentage = total ? Math.round((finished / total) * 100) : 0;
  $("contextMissionProgress").value = percentage;
  $("contextMissionProgress").textContent = `${percentage}%`;
  $("contextMissionProgressLabel").textContent = total
    ? `${finished} of ${total} runtime steps complete`
    : "No runtime steps";
}

function artifactReferences(executive) {
  const references = new Map();
  (executive.runtime_activity || []).forEach((step) => {
    if (!step.evidence_reference) return;
    references.set(step.evidence_reference, {
      reference: step.evidence_reference,
      label: step.capability_id || step.step_type || "Runtime evidence",
      state: step.verification_state || step.status || "recorded",
    });
  });
  (executive.timeline || []).forEach((event) => {
    if (!event.evidence_reference) return;
    references.set(event.evidence_reference, {
      reference: event.evidence_reference,
      label: event.source_event || event.phase || "Mission evidence",
      state: event.status || "recorded",
    });
  });
  return [...references.values()];
}

function renderArtifacts(executive) {
  const artifacts = artifactReferences(executive);
  const sidebarHtml = artifacts.slice(0, 12).map((artifact) => `
    <div class="artifact-item" data-component="evidence-reference">
      <span>${escapeHtml(artifact.state)}</span>
      <strong>${escapeHtml(artifact.label)}</strong>
      <small>${escapeHtml(artifact.reference)}</small>
    </div>
  `).join("") || `<p class="muted">No runtime artifacts recorded for the selected mission.</p>`;
  if ($("sidebarArtifactList")) $("sidebarArtifactList").innerHTML = sidebarHtml;
  if ($("contextArtifactList")) {
    $("contextArtifactList").innerHTML = artifacts.slice(0, 5).map((artifact) => `
      <div class="context-artifact-item" data-component="evidence-reference">
        <span aria-hidden="true">◇</span>
        <div><strong>${escapeHtml(artifact.label)}</strong><small>${escapeHtml(artifact.reference)}</small></div>
      </div>
    `).join("") || `<p class="muted">No verified artifacts recorded.</p>`;
  }
}

function renderContextPanel(executive) {
  const model = executive.model_truth || {};
  const verification = String(executive.verification_state || "Not recorded");
  const judgeStep = [...(executive.runtime_activity || [])].reverse().find((step) =>
    step.capability_id === "judge.verify" || step.step_type === "judge"
  );
  $("contextVerification").textContent = verification;
  $("contextVerification").dataset.state = verification.toLowerCase();
  $("contextVerificationDetail").textContent = verification === "VERIFIED"
    ? "Verification Contract accepted the recorded mission evidence."
    : verification === "Not recorded"
      ? "No selected mission verification."
      : "Review the mission evidence and next action before relying on this result.";
  $("contextJudge").textContent = judgeStep ? judgeStep.verification_state || judgeStep.status || "Recorded" : "Not invoked";
  $("contextJudgeDetail").textContent = judgeStep
    ? `${judgeStep.runtime || "runtime not recorded"} · evidence ${judgeStep.evidence_reference || "not recorded"}`
    : "No Judge runtime step recorded.";
  $("contextRuntimeModel").textContent = model.actual_model
    ? `${model.requested_model || "not recorded"} → ${model.selected_model || "not recorded"} → ${model.actual_model}`
    : "Not used";
  $("contextModelFallback").textContent = model.actual_model
    ? model.fallback
      ? `Fallback used · ${model.fallback_reason || "reason not recorded"}`
      : "Fallback not used."
    : model.status === "NOT_RECORDED"
      ? `Model identity not recorded · ${model.fallback_reason || "fallback unknown"}`
      : "Fallback not applicable.";
  renderContextMission(executive);
  renderRecentActivity(executive.timeline || []);
  renderExecutiveNotes(executive);
}

function renderContextMission(executive) {
  const mission = executive.current_mission || {};
  const missionState = String(executive.mission_state || "Idle");
  const timeline = executive.timeline || [];
  const latestEvent = timeline[timeline.length - 1] || {};
  $("contextMissionHeading").textContent = mission.user_goal || "No active mission";
  $("contextMissionState").textContent = missionState.replace(/_/g, " ");
  $("contextMissionState").dataset.state = missionState.toLowerCase();
  $("contextMissionPhase").textContent = latestEvent.phase || phaseForMissionState(missionState.toUpperCase());
}

function renderRecentActivity(events) {
  if (!$("contextRecentActivity")) return;
  $("contextRecentActivity").innerHTML = events.slice(-6).reverse().map((event) => `
    <div class="context-activity-item ${streamClass(event.status)}">
      <span aria-hidden="true"></span>
      <div>
        <strong>${escapeHtml(event.source_event || event.phase || "Runtime event")}</strong>
        <small>${escapeHtml(formatEventTime(event.timestamp))}</small>
      </div>
    </div>
  `).join("") || `<p class="muted">No mission activity recorded.</p>`;
}

function renderExecutiveNotes(executive) {
  if (!$("contextExecutiveNotes")) return;
  const blockers = executive.blockers || [];
  const recommendations = executive.recommendations || [];
  const notes = [
    ...blockers.slice(0, 2).map((blocker) => ({
      kind: "Blocker",
      text: blocker.message || blocker.reason || blocker.dependency || formatOfficeValue(blocker),
    })),
    ...recommendations.slice(-2).reverse().map((recommendation) => ({
      kind: recommendation.verification_state || "Recommendation",
      text: recommendation.recommendation || recommendation.next_action || "",
    })),
  ].filter((note) => note.text);
  $("contextExecutiveNotes").innerHTML = notes.map((note) => `
    <div class="context-note">
      <span>${escapeHtml(note.kind)}</span>
      <p>${escapeHtml(truncateText(note.text, 260))}</p>
    </div>
  `).join("") || `<p class="muted">No recommendation or blocker recorded.</p>`;
}

function renderResearchOffice(office) {
  const html = [
    renderOfficeSection("Queries", office.active_research || [], (item) => `${item.query || "Query not recorded"} · ${item.provider || "provider not recorded"}`),
    renderOfficeSection("Sources", office.sources_found || [], (item) => `${item.title || item.url || item.source_id || "Source"} · ${item.freshness || "freshness unknown"}`),
    renderOfficeSection("Findings", office.findings || [], (item) => `${item.classification || "UNKNOWN"} · ${truncateText(item.statement || "", 260)}`),
    renderOfficeSection("Flint Memories", office.flint_memories || [], (item) => `${item.record_id || "record"} · ${item.source_event || "memory event"}`),
    renderOfficeSection("Unknowns", office.unknowns || [], (item) => truncateText(typeof item === "string" ? item : JSON.stringify(item), 260)),
  ].filter(Boolean).join("");
  const empty = `<p class="muted">No research activity recorded for this mission.</p>`;
  if ($("researchOfficePanel")) $("researchOfficePanel").innerHTML = html || empty;
  if ($("researchOfficeDetail")) $("researchOfficeDetail").innerHTML = html || empty;
}

function renderCapabilityOffice(office) {
  if (!$("capabilityOfficePanel")) return;
  const html = [
    renderOfficeSection("Resolved", office.resolved_capability || [], (item) => `${item.requested_capability || item.requirement_id || "capability"} → ${item.selected_capability || "unavailable"} · ${item.status || "UNKNOWN"} · ${item.adapter || "no adapter"} / ${item.runtime || "no runtime"} / ${item.connector || "no connector"}`),
    renderOfficeSection("Missing Dependencies", office.missing_dependencies || [], (item) => `${item.type || "dependency"} · ${item.dependency || item.capability_id || "not recorded"}`),
    renderOfficeSection("Next Setup Actions", office.recommendations || [], (item) => `${item.capability_id || "capability"} · ${item.recommendation || ""}`),
  ].filter(Boolean).join("");
  $("capabilityOfficePanel").innerHTML = html || `<p class="muted">No capability resolution recorded for this mission.</p>`;
}

function renderRecommendationPanel(recommendations) {
  if (!$("recommendationPanel")) return;
  $("recommendationPanel").innerHTML = recommendations.map((item) => `
    <div class="office-record">
      <strong>${escapeHtml(item.verification_state || "UNKNOWN")}</strong>
      <p>${escapeHtml(truncateText(item.recommendation || "", 1200))}</p>
      <small>Confidence ${escapeHtml(item.confidence ?? "not recorded")} · next ${escapeHtml(formatOfficeValue(item.next_action))}</small>
      <small>Evidence ${escapeHtml((item.evidence || []).join(", ") || "not recorded")}</small>
    </div>
  `).join("") || `<p class="muted">No verified recommendation recorded.</p>`;
}

function renderEngineeringOffice(office) {
  if (!$("engineeringTicketPanel")) return;
  if (!office.detected_issue) {
    $("engineeringTicketPanel").innerHTML = `<p class="muted">No verified engineering ticket recorded.</p>`;
    return;
  }
  $("engineeringTicketPanel").innerHTML = `
    <div class="office-record">
      <strong>${escapeHtml(office.ticket_state || "OPEN")}</strong>
      <p><b>Issue</b><br>${escapeHtml(office.detected_issue)}</p>
      <p><b>Proposed implementation</b><br>${escapeHtml(office.suggested_fix || "Not recorded")}</p>
      <p><b>Validation</b><br>${escapeHtml(formatOfficeValue(office.validation_status))}</p>
      <small>Evidence ${escapeHtml(formatOfficeValue(office.evidence))}</small>
    </div>
  `;
}

function renderOfficeSection(title, items, describe) {
  if (!items.length) return "";
  return `
    <section class="office-section">
      <h3>${escapeHtml(title)}</h3>
      ${items.slice(0, 8).map((item) => `<div class="office-record"><p>${escapeHtml(describe(item))}</p></div>`).join("")}
    </section>
  `;
}

function formatOfficeValue(value) {
  if (Array.isArray(value)) return value.map((item) => typeof item === "string" ? item : JSON.stringify(item)).join(" · ");
  if (value && typeof value === "object") return JSON.stringify(value);
  return String(value ?? "not recorded");
}

function truncateText(value, limit) {
  const text = String(value || "");
  return text.length > limit ? `${text.slice(0, limit)}…` : text;
}

function formatEventTime(value) {
  if (!value) return "timestamp not recorded";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? String(value) : parsed.toLocaleString();
}

function streamClass(status) {
  const normalized = String(status || "").toLowerCase();
  if (normalized.includes("fail") || normalized.includes("error")) return "failed";
  if (normalized.includes("approval") || normalized.includes("waiting") || normalized.includes("review")) return "warning";
  if (normalized.includes("complete") || normalized.includes("recorded") || normalized.includes("verified")) return "complete";
  return "active";
}

async function loadPresence() {
  if (!$("presenceCore")) return;
  try {
    const data = await api("/api/presence");
    if (!data.ok) return;
    renderPresence(data.presence || {});
  } catch (error) {
    console.warn("[FusionDeskTrace] presence unavailable", error);
  }
}

function renderPresence(presence) {
  const current = presence.state || {};
  const events = presence.events || [];
  const stateLabel = current.state || "idle";
  const severity = current.severity || "info";
  const latest = events[events.length - 1] || {};
  const presentation = alphaPresenceForRuntimeState(stateLabel, severity, latest.message);
  setAlphaPresence(presentation.label, presentation.message, presentation.tone, latest.event_type || current.last_event_type || "Presence Engine snapshot");
  $("presenceEvents").innerHTML = events.slice(-8).reverse().map((event) => `
    <div class="presence-event ${escapeHtml(event.severity || "info")}">
      <span>${escapeHtml(event.source || "system")}</span>
      <strong>${escapeHtml(event.event_type || "event")}</strong>
      <small>${escapeHtml(event.message || event.state || "")}</small>
    </div>
  `).join("") || `<p class="muted">No presence events available.</p>`;
}

function alphaPresenceForRuntimeState(stateLabel, severity, message) {
  const value = String(stateLabel || "idle").toLowerCase();
  const verification = String(state.executiveView?.verification_state || "unknown").toUpperCase();
  if (severity === "error" || value.includes("fail") || value.includes("disconnect")) {
    return { label: "Failed", message: message || "Execution stopped; review the recorded failure.", tone: "failed" };
  }
  if (severity === "warning" || value.includes("wait") || value.includes("approval") || value.includes("block")) {
    return { label: "Waiting", message: message || "Fusion is waiting for a decision or dependency.", tone: "waiting" };
  }
  if (value.includes("listen")) {
    return { label: "Listening", message: message || "Fusion is receiving input.", tone: "listening" };
  }
  if ((value.includes("respond") || value.includes("complete")) && verification === "VERIFIED") {
    return { label: "Completed", message: message || "A verified result is ready.", tone: "completed" };
  }
  if (value.includes("complete")) {
    return { label: "Executing", message: "Runtime finished; verification is still pending.", tone: "executing" };
  }
  if (value.includes("execut") || value.includes("runtime") || value.includes("judg") || value.includes("verif") || value.includes("research")) {
    return { label: "Executing", message: message || "Fusion is executing the current mission.", tone: "executing" };
  }
  if (value.includes("understand") || value.includes("plan") || value.includes("receiv")) {
    return { label: "Thinking", message: message || "Fusion is interpreting the command.", tone: "thinking" };
  }
  return { label: "Idle", message: message || "Ready for executive intent.", tone: "idle" };
}

function setAlphaPresence(label, message, tone, source) {
  if (!$("presenceCore")) return;
  $("presenceStateLabel").textContent = label;
  $("presenceCore").className = `presence-orb ${tone}`;
  $("presenceCore").dataset.state = tone;
  $("presenceCore").dataset.evidenceSource = source || "not recorded";
  $("presenceMessage").textContent = message;
}

async function loadSystemHealth() {
  if (!$("systemHealthSummary")) return;
  const data = await api("/api/system/health");
  if ($("contextDiagnostics")) {
    $("contextDiagnostics").textContent = data.ok ? "Healthy" : "Degraded";
    if ($("contextPanelState")) $("contextPanelState").textContent = data.ok ? "Live runtime" : "Runtime degraded";
    $("contextDiagnosticsDetail").textContent = [
      data.router_status,
      data.execution_engine_status,
      data.seat_assignment_status,
    ].filter(Boolean).join(" · ") || "No current diagnostic detail.";
  }
  if (!data.ok) {
    $("systemHealthSummary").innerHTML = `<p class="muted">${escapeHtml(data.message || "System health unavailable.")}</p>`;
    return;
  }
  renderSystemHealth(data);
}

async function loadBugReadyAlert() {
  const alert = $("bugreadyAlert");
  if (!alert) return;
  try {
    const data = await api("/api/diagnostics/incidents");
    const active = data.active_alert;
    state.activeIncident = active || null;
    if (!active) {
      alert.classList.add("hidden");
      alert.innerHTML = "";
      return;
    }
    alert.classList.remove("hidden");
    alert.innerHTML = `
      <div>
        <span class="bugready-severity">${escapeHtml(active.severity || "incident")}</span>
        <strong>${escapeHtml(active.problem || "FusionDesk is degraded.")}</strong>
        <p>Affected: ${escapeHtml(active.affected_capability || "Unknown")} · Cause: ${escapeHtml(active.likely_cause || "Unknown")} · State: ${escapeHtml(active.current_state || "No recovery selected")}</p>
      </div>
      <div class="bugready-actions">
        <button id="bugreadyDiagnoseBtn" type="button">Diagnose</button>
        <button id="bugreadyDetailsBtn" class="primary" type="button">View Details</button>
      </div>
    `;
    $("bugreadyDiagnoseBtn").addEventListener("click", async () => {
      await runDiagnosticScan();
    });
    $("bugreadyDetailsBtn").addEventListener("click", async () => {
      showView("settings");
      await loadDiagnosticsSettings();
    });
  } catch (error) {
    console.warn("[FusionDeskTrace] BugReady incidents unavailable", error);
    alert.classList.add("hidden");
  }
}

async function runDiagnosticScan() {
  toast("Running diagnostics...");
  await api("/api/diagnostics/scan", { method: "POST", body: "{}" });
  await Promise.allSettled([loadBugReadyAlert(), loadDiagnosticsSettings()]);
}

async function loadDiagnosticsSettings() {
  if (!$("diagnosticsIncidents")) return;
  const data = await api("/api/diagnostics/incidents?include_resolved=true");
  const incidents = data.incidents || [];
  $("diagnosticsIncidents").innerHTML = incidents.map((incident) => `
    <div class="incident-row">
      <div>
        <span>${escapeHtml(incident.severity || "unknown")} · ${escapeHtml(incident.status || "unknown")}</span>
        <strong>${escapeHtml(incident.symptom || "Unknown incident")}</strong>
        <small>${escapeHtml(incident.component || "Unknown component")}</small>
      </div>
      <div>
        <span>Likely Cause</span>
        <strong>${escapeHtml(incident.likely_cause || "Unknown")}</strong>
      </div>
      <div>
        <span>Recovery</span>
        <strong>${escapeHtml(incident.recommended_action || "None")} · ${escapeHtml(incident.repair_level || "unknown")}</strong>
      </div>
      <div>
        <span>Validation</span>
        <strong>${escapeHtml(incident.validation?.message || (incident.validation?.passed ? "Passed" : "Not validated"))}</strong>
      </div>
    </div>
  `).join("") || `<p class="muted">No active incidents.</p>`;
}

function renderSystemHealth(data) {
  const summary = [
    ["Router", data.router_status],
    ["Execution Engine", data.execution_engine_status],
    ["Seat Assignment", data.seat_assignment_status],
    ["Streaming", data.streaming_status],
    ["Memory", data.memory_health?.session_store],
    ["Latency", formatLatency(data.latency_ms)],
    ["Cost", data.cost || "Not Connected"],
    ["Success Rate", data.success_rate == null ? "Not Connected" : `${Math.round(data.success_rate * 100)}%`],
    ["Failover Chain", (data.failover_chain || []).join(" → ") || "Not Connected"],
  ];
  $("systemHealthSummary").innerHTML = summary.map(([label, value]) => `
    <div class="health-card">
      <span>${escapeHtml(label)}</span>
      ${statusBadge(value)}
    </div>
  `).join("");

  const last = data.last_execution_result || {};
  const execution = last.execution || last;
  $("lastExecutionResult").innerHTML = `
    <div class="metric"><span>Status</span><strong>${escapeHtml(last.status || (last.ok === true ? "Success" : last.ok === false ? "Failure" : "Not Connected"))}</strong></div>
    <div class="metric"><span>Model</span><strong>${escapeHtml(execution.model || last.model || "Not Connected")}</strong></div>
    <div class="metric"><span>Latency</span><strong>${escapeHtml(formatLatency(last.latency_ms || execution.latency_ms))}</strong></div>
    <div class="metric"><span>Error</span><strong>${escapeHtml(last.error || execution.error || "None recorded")}</strong></div>
  `;

  $("connectorHealth").innerHTML = (data.connector_health || []).map((connector) => `
    <div class="health-row">
      <div>
        <span>${escapeHtml(connector.category || "connector")}</span>
        <strong>${escapeHtml(connector.name || connector.id)}</strong>
        <small>${escapeHtml(connector.detail || "")}</small>
      </div>
      ${statusBadge(connector.health)}
    </div>
  `).join("") || `<p class="muted">No connectors registered.</p>`;

  if ($("capabilityAccess")) {
    const capabilities = data.capability_access?.capabilities || [];
    $("capabilityAccess").innerHTML = capabilities.map((capability) => {
      const missing = (capability.missing_environment_variables || []).join(", ");
      const nextAction = capability.next_setup_action || "No setup action recorded.";
      const evidence = capability.reachable
        ? `Verified ${capability.last_verified_at || "now"}`
        : capability.failure_reason || "No reachability proof recorded.";
      return `
        <div class="health-row capability-access-row">
          <div>
            <span>${escapeHtml(capability.connector_id || "runtime")}</span>
            <strong>${escapeHtml(capability.capability_id)}</strong>
            <small>${escapeHtml(evidence)}</small>
            <small>Runtime: ${escapeHtml(capability.runtime || "Not wired")} · Approval: ${capability.approval_required ? "required for protected use" : "not required"}</small>
            ${missing ? `<small>Missing environment variable: ${escapeHtml(missing)}</small>` : ""}
            ${capability.reachable ? "" : `<small>Next: ${escapeHtml(nextAction)}</small>`}
          </div>
          ${statusBadge(capability.state)}
        </div>
      `;
    }).join("") || `<p class="muted">No capability-access evidence available.</p>`;
  }

  $("modelOrchestrator").innerHTML = (data.model_orchestrator || []).map((model) => `
    <div class="model-row">
      <div>
        <span>${escapeHtml(model.provider || model.connector || "provider")}</span>
        <strong>${escapeHtml(model.model_id)}</strong>
        <small>${escapeHtml(model.label || model.seat || "")}</small>
      </div>
      <div>${statusBadge(model.health)}<small>${escapeHtml(model.registry_status || "")}</small></div>
      <div><span>Latency</span><strong>${escapeHtml(formatLatency(model.latency_ms))}</strong></div>
      <div><span>Cost</span><strong>${escapeHtml(model.cost_estimate || "Not Connected")}</strong></div>
      <div><span>Tokens</span><strong>${escapeHtml(model.token_usage?.total || 0)}</strong></div>
      <div><span>Success</span><strong>${escapeHtml(model.success_count || 0)}</strong></div>
      <div><span>Failure</span><strong>${escapeHtml(model.failure_count || 0)}</strong></div>
      <div><span>Priority</span><strong>${escapeHtml(model.fallback_priority || "Not Connected")}</strong></div>
      <div class="last-error"><span>Last Error</span><strong>${escapeHtml(model.last_error || "None recorded")}</strong></div>
    </div>
  `).join("") || `<p class="muted">No model metrics registered.</p>`;
}

function formatLatency(value) {
  return value == null ? "Not Connected" : `${value} ms`;
}

function statusBadge(value) {
  const text = String(value || "Not Connected");
  const status = text.toLowerCase();
  const cls = status.includes("not connected") || status.includes("error") || status.includes("failure")
    ? "bad"
    : status.includes("ready") || status === "connected" || status.includes("healthy") || status.includes("success")
    ? "good"
    : status.includes("configured") || status.includes("not run")
      ? "warn"
      : "bad";
  return `<strong class="status-badge ${cls}">${escapeHtml(text)}</strong>`;
}

async function action(path, successPrefix) {
  toast("Working...");
  const data = await api(path, { method: "POST", body: "{}" });
  toast(data.message || (data.ok ? successPrefix : "Something did not work."));
  await refresh();
}

function escapeHtml(content) {
  return String(content).replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
}

async function copyText(text, label = "Copied.") {
  try {
    await navigator.clipboard.writeText(text);
    toast(label);
  } catch {
    const area = document.createElement("textarea");
    area.value = text;
    area.style.position = "fixed";
    area.style.left = "-9999px";
    document.body.appendChild(area);
    area.focus();
    area.select();
    document.execCommand("copy");
    area.remove();
    toast(label);
  }
}

function renderSeatAssignment(data) {
  const seats = (data.seat_assignments || []).map((item) => `
    <div class="seat-card">
      <span>${escapeHtml(item.seat)}</span>
      <strong>${escapeHtml(item.model)}</strong>
      <p>${escapeHtml(item.reason)}</p>
    </div>
  `).join("");
  const warnings = (data.warnings || []).length
    ? `<div class="warning-list">${data.warnings.map((warning) => `<p>${escapeHtml(warning)}</p>`).join("")}</div>`
    : `<p class="muted">No warnings.</p>`;
  $("seatSummary").innerHTML = `
    <div class="metric"><span>Selected Skill</span><strong>${escapeHtml(data.selected_skill)}</strong></div>
    <div class="metric"><span>Mode</span><strong>${escapeHtml(data.mode)}</strong></div>
    <div class="metric"><span>Connectors</span><strong>${escapeHtml((data.connectors || []).join(", "))}</strong></div>
    <div class="metric"><span>Cost Tier</span><strong>${escapeHtml(data.estimated_cost_tier)}</strong></div>
    <div class="metric"><span>Confidence</span><strong>${escapeHtml(data.confidence)}</strong></div>
    <div class="seat-cards">${seats}</div>
    ${warnings}
  `;
}

function fusionDeskMessage(data) {
  return JSON.stringify({
    selected_skill: data.selected_skill,
    mode: data.mode,
    connectors: data.connectors,
    seat_assignments: data.seat_assignments,
    estimated_cost_tier: data.estimated_cost_tier,
    confidence: data.confidence,
    warnings: data.warnings || [],
  }, null, 2);
}

document.querySelectorAll(".nav").forEach((button) => {
  button.addEventListener("click", () => {
    showView(button.dataset.view, button);
    if (button.dataset.view === "executive" && button.dataset.homePanel) {
      activateSidebarPanel(button.dataset.homePanel, button);
    }
    if (button.dataset.view === "settings") loadDiagnosticsSettings();
  });
});

document.querySelectorAll(".operations-node").forEach((node) => {
  node.addEventListener("click", () => {
    const event = [...(state.executiveView?.timeline || [])]
      .reverse()
      .find((item) => operationsNodeForEvent(item) === node.dataset.nodeId);
    if (event) selectOperationsEvent(event.event_id, { scrollTimeline: true });
  });
});

if ($("operationsReplayBtn")) {
  $("operationsReplayBtn").addEventListener("click", () => {
    const missionId = state.executiveView?.current_mission?.id;
    if (!missionId) return;
    state.operationsEventQueue = [];
    clearTimeout(state.operationsFrameTimer);
    state.operationsFrameTimer = null;
    $("operationsReplayBtn").disabled = true;
    startExecutiveEventStream(null, missionId, { fromBeginning: true });
  });
}

window.addEventListener("resize", positionOperationsEdges);

function showView(view, activeButton = null) {
  document.querySelectorAll(".nav, .view").forEach((el) => el.classList.remove("active"));
  const button = activeButton || document.querySelector(`.nav[data-view="${CSS.escape(view)}"]`);
  if (button) button.classList.add("active");
  if ($(view)) $(view).classList.add("active");
}

function activateSidebarPanel(panelName, activeButton = null) {
  state.activeSidebarPanel = panelName;
  document.querySelectorAll("[data-sidebar-panel]").forEach((panel) => {
    const active = panel.dataset.sidebarPanel === panelName;
    panel.hidden = !active;
    panel.classList.toggle("active", active);
  });
  if (activeButton) {
    document.querySelectorAll(".primary-navigation .nav").forEach((button) => button.classList.remove("active"));
    activeButton.classList.add("active");
  } else {
    const button = document.querySelector(`.primary-navigation .nav[data-home-panel="${CSS.escape(panelName)}"]`);
    if (button) {
      document.querySelectorAll(".primary-navigation .nav").forEach((item) => item.classList.remove("active"));
      button.classList.add("active");
    }
  }
}

$("refreshBtn").addEventListener("click", refresh);
$("startBtn").addEventListener("click", () => action("/api/model/start", "Model started."));
$("startModelBtn").addEventListener("click", () => action("/api/model/start", "Model started."));
$("stopModelBtn").addEventListener("click", () => action("/api/model/stop", "Model stopped."));
$("phoneTestBtn").addEventListener("click", () => action("/api/phone/test", "Message sent."));
$("flintGithubBtn").addEventListener("click", () => action("/api/flint/github", "Opening Flint."));
if ($("diagnosticsScanBtn")) $("diagnosticsScanBtn").addEventListener("click", runDiagnosticScan);
$("seatForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const task = $("seatTask").value.trim();
  if (!task) {
    toast("Add a task first.");
    return;
  }
  $("seatSummary").innerHTML = `<p class="muted">Assigning seats...</p>`;
  const data = await api("/api/fusiondesk/assign", {
    method: "POST",
    body: JSON.stringify({
      task,
      skill: $("seatSkill").value.trim(),
      mode: $("seatMode").value,
      costPreference: $("seatCost").value,
      qualityPreference: $("seatQuality").value,
    }),
  });
  if (!data.ok) {
    $("seatSummary").innerHTML = `<p class="muted">Error: ${escapeHtml(data.message || "Assignment failed.")}</p>`;
    return;
  }
  renderSeatAssignment(data);
});

$("tradeReviewForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("tradeReviewResult").textContent = "Running trade review...";
  const data = await api("/api/trademaster/review", {
    method: "POST",
    body: JSON.stringify({
      ticker: $("tradeTicker").value.trim(),
      direction: $("tradeDirection").value.trim(),
      entry: $("tradeEntry").value.trim(),
      exit: $("tradeExit").value.trim(),
      thesis: $("tradeThesis").value.trim(),
      notes: $("tradeNotes").value.trim(),
    }),
  });
  $("tradeReviewResult").textContent = data.message || (data.ok ? "Trade review complete." : "Trade review failed.");
  if (data.ok) await loadTradeMaster();
});

$("executiveForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const userGoal = $("executiveGoal").value.trim();
  const submitButton = event.currentTarget.querySelector('button[type="submit"]');
  if (!userGoal) {
    toast("Add an executive outcome first.");
    return;
  }
  $("executiveCurrent").innerHTML = `<p class="muted">Executive Command Center is running the CEO loop...</p>`;
  setAlphaPresence("Thinking", "Interpreting the executive intent.", "thinking", "Executive command submission");
  submitButton.disabled = true;
  submitButton.setAttribute("aria-label", "Mission active");
  announceExecutive("Executive command received. Mission planning has started.", { key: `submitted:${userGoal}` });
  let data;
  try {
    data = await api("/api/executive/commands", {
      method: "POST",
      body: JSON.stringify({ user_goal: userGoal }),
    });
  } catch (error) {
    data = { ok: false, message: error.message || "The Executive service could not be reached." };
  } finally {
    submitButton.disabled = false;
    submitButton.setAttribute("aria-label", "Execute executive mission");
  }
  if (!data.ok) {
    $("executiveCurrent").innerHTML = `<p class="muted">Error: ${escapeHtml(data.message || "Executive command failed.")}</p>`;
    setAlphaPresence("Failed", data.message || "Execution stopped; review the failure.", "failed", "Executive command failure");
    announceExecutive(`Executive command failed. ${data.message || "Failure evidence was not returned."}`, {
      urgent: true,
      key: `submit-failed:${userGoal}:${data.message || ""}`,
    });
    return;
  }
  renderExecutiveCommand(data.command);
  if (data.executive) renderExecutiveView(data.executive);
  $("executiveGoal").value = "";
  await Promise.allSettled([loadExecutiveDashboard(), loadMissions(), loadPresence()]);
});

$("executiveGoal").addEventListener("focus", () => {
  if (!state.currentExecutiveCommand) {
    setAlphaPresence("Listening", "Command field active. Audio capture is not enabled.", "listening", "Canonical text command focus");
  }
});

$("executiveGoal").addEventListener("blur", () => {
  if (!state.currentExecutiveCommand && !$("executiveGoal").value.trim()) {
    setAlphaPresence("Idle", "Ready for executive intent.", "idle", "Canonical command surface ready");
  }
});
refresh();
