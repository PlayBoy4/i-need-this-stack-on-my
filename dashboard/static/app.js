const state = {
  currentMission: null,
  currentExecutiveCommand: null,
  executiveView: null,
  executiveEventSource: null,
  activeIncident: null,
  lastAnnouncementKey: null,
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
  if (!$("missionList")) return;
  const data = await api("/api/missions");
  if (!data.ok) {
    $("missionList").innerHTML = `<p class="muted">${escapeHtml(data.message || "Missions unavailable.")}</p>`;
    return;
  }
  const missions = data.missions || [];
  $("missionList").innerHTML = missions.map((mission) => `
    <button class="mission-row" type="button" data-mission-id="${escapeHtml(mission.id)}">
      <span>${escapeHtml(mission.status || "unknown")}</span>
      <strong>${escapeHtml(mission.user_goal || mission.id)}</strong>
      <small>${escapeHtml(mission.task_count || 0)} tasks · approval ${mission.approvals_required ? "needed" : "not needed"}</small>
    </button>
  `).join("") || `<p class="muted">No saved missions yet.</p>`;
  document.querySelectorAll(".mission-row").forEach((button) => {
    button.addEventListener("click", async () => {
      const mission = await api(`/api/missions/${encodeURIComponent(button.dataset.missionId)}`);
      if (mission.ok) renderMission(mission.mission);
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
      <strong>${escapeHtml(step)}</strong>
    </div>
  `).join("");
  renderExecutiveCommand(data.last_command);
  if (data.agent_status_note) {
    $("executiveMetrics").insertAdjacentHTML(
      "beforeend",
      `<div class="executive-card wide-note"><span>Agent Runtime</span><strong>${escapeHtml(data.agent_status_note)}</strong></div>`
    );
  }
  $("executiveCommands").innerHTML = (data.commands || []).map((command) => `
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
    <div class="metric"><span>ID</span><strong>${escapeHtml(command.id)}</strong></div>
    <div class="metric"><span>Status</span><strong>${escapeHtml(command.status)}</strong></div>
    <div class="metric"><span>Mission</span><strong>${escapeHtml(missionId)}</strong></div>
    <div class="metric"><span>Approval Needed</span><strong>${command.approvals_required ? "Yes" : "No"}</strong></div>
    <div class="metric"><span>Memory Path</span><strong>${escapeHtml(command.memory_path || "Not saved")}</strong></div>
    <p class="muted">${escapeHtml(command.report || command.user_goal || "")}</p>
    <div class="ceo-loop compact-loop">
      ${(command.loop || []).map((item, index) => `
        <div class="loop-step">
          <span>${index + 1}</span>
          <strong>${escapeHtml(item.stage || "step")}</strong>
          <small>${escapeHtml(item.status || "")}</small>
        </div>
      `).join("")}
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

function startExecutiveEventStream(commandId, missionId) {
  if (!window.EventSource) return;
  if (state.executiveEventSource) state.executiveEventSource.close();
  const query = commandId
    ? `?command_id=${encodeURIComponent(commandId)}`
    : missionId
      ? `?mission_id=${encodeURIComponent(missionId)}`
      : "";
  const source = new EventSource(`/api/executive/events${query}`);
  state.executiveEventSource = source;
  source.addEventListener("executive.snapshot", (event) => {
    try {
      renderExecutiveView(JSON.parse(event.data));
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

function renderExecutiveView(executive) {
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
  announceExecutiveViewState(executive);
  renderMissionTimeline(executive.timeline || []);
  renderResearchOffice(executive.research_office || {});
  renderCapabilityOffice(executive.capability_office || {});
  renderRecommendationPanel(executive.recommendations || []);
  renderEngineeringOffice(executive.engineering_office || {});
}

function announceExecutiveViewState(executive) {
  const mission = executive.current_mission || {};
  const missionState = String(executive.mission_state || "idle").toUpperCase();
  const verificationState = String(executive.verification_state || "unknown").toUpperCase();
  const missionId = mission.id || executive.mission_id || "no-mission";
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
    <div class="stream-row ${streamClass(event.status)}">
      <span>${escapeHtml(event.phase || "Executive")}</span>
      <strong>${escapeHtml(event.source_event || "runtime.event")}</strong>
      <small>
        ${escapeHtml(formatEventTime(event.timestamp))} · ${escapeHtml(event.status || "RECORDED")}
        · evidence ${escapeHtml(event.evidence_reference || "not recorded")}
        · source ${escapeHtml(event.source || "not recorded")}
        ${event.message ? `<br>${escapeHtml(event.message)}` : ""}
      </small>
    </div>
  `).join("") || `<p class="muted">No persisted mission events recorded.</p>`;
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
  const coreClass = severity === "error"
    ? "failure"
    : severity === "warning"
      ? "warning"
      : ["mission_active", "planning", "executing", "runtime_active", "judging"].includes(stateLabel)
        ? "mission"
        : "idle";
  $("presenceStateLabel").textContent = stateLabel.replace(/_/g, " ");
  $("presenceCore").className = `presence-core ${coreClass}`;
  const latest = events[events.length - 1] || {};
  $("presenceMessage").textContent = latest.message || "No presence event recorded yet.";
  $("presenceEvents").innerHTML = events.slice(-8).reverse().map((event) => `
    <div class="presence-event ${escapeHtml(event.severity || "info")}">
      <span>${escapeHtml(event.source || "system")}</span>
      <strong>${escapeHtml(event.event_type || "event")}</strong>
      <small>${escapeHtml(event.message || event.state || "")}</small>
    </div>
  `).join("") || `<p class="muted">No presence events available.</p>`;
}

async function loadSystemHealth() {
  if (!$("systemHealthSummary")) return;
  const data = await api("/api/system/health");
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
    showView(button.dataset.view);
    if (button.dataset.view === "settings") loadDiagnosticsSettings();
  });
});

function showView(view) {
  document.querySelectorAll(".nav, .view").forEach((el) => el.classList.remove("active"));
  const button = document.querySelector(`.nav[data-view="${CSS.escape(view)}"]`);
  if (button) button.classList.add("active");
  if ($(view)) $(view).classList.add("active");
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
  if (!userGoal) {
    toast("Add an executive outcome first.");
    return;
  }
  $("executiveCurrent").innerHTML = `<p class="muted">Executive Command Center is running the CEO loop...</p>`;
  announceExecutive("Executive command received. Mission planning has started.", { key: `submitted:${userGoal}` });
  const data = await api("/api/executive/commands", {
    method: "POST",
    body: JSON.stringify({ user_goal: userGoal }),
  });
  if (!data.ok) {
    $("executiveCurrent").innerHTML = `<p class="muted">Error: ${escapeHtml(data.message || "Executive command failed.")}</p>`;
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
refresh();
