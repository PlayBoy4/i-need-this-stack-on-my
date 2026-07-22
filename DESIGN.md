# FusionDesk Design Contract

Status: canonical UI contract
Audience: human designers, frontend engineers, Codex agents, Claude agents, UI specialists
Scope: FusionDesk interface, visual system, presence behavior, and UI contribution rules
Runtime authority: this document does not change runtime architecture or Executive behavior

Every UI contributor must read this file before changing FusionDesk's interface.

This document is a contract, not a mood board. It defines what FusionDesk may show, what it must hide, what visual states mean, and how contributors should decide whether a UI change belongs in the Command Center.

## Table Of Contents

1. Product Identity
2. Interface Hierarchy
3. Executive Offices
4. Research Workflow
5. Visual System
6. Presence States
7. Voice-Ready Behavior
8. Accessibility
9. Forbidden Patterns
10. Agent Instructions
11. Validation Checklist
12. Open Design Decisions

## 1. Product Identity

FusionDesk is an executive operating environment. Fusion is a presence, not a program.

Fusion is not a pile of tools, a dashboard wrapped around scripts, a decorative agent animation, or a registry of imagined abilities. Fusion receives intent, observes state, delegates execution to verified runtimes, judges results, records memory, and returns proof.

The user's work remains central. The interface must never make FusionDesk itself the main object of attention unless the user is diagnosing FusionDesk. The primary screen should keep the mission, approval, verified result, and active workspace in front.

Fusion occupies the periphery. Its visual presence should feel alive, attentive, and ready, but it should not crowd the work. Presence belongs in a narrow peripheral system, not as a full-screen character or spectacle.

Voice is the future primary interface. Typed commands are valid today. Long term, users should direct Fusion through natural executive speech, with the visual layer showing mission state, evidence, risk, approvals, artifacts, and results.

Visuals provide intuition. They should help the user understand what Fusion is doing, what it knows, what it needs, and what has been proven.

Telemetry serves Fusion, not the user. Raw traces, connector internals, model details, logs, and diagnostics should support audits and repair. They should not become permanent visual noise on the primary screen.

Every visual represents a real event.

### Executive Truth

Fusion is an executive operating environment, not an animation.

Every executive-facing visualization is a truthful projection of runtime.

Fusion never fabricates cognition.

Fusion never pretends to think.

The interface may simplify reality, but it must never invent it.

Every animation, status indicator, execution path, Presence behavior, voice interaction, notification, and executive summary must correspond to an actual runtime event.

If an event did not occur, the interface must not imply that it did.

Truthfulness takes precedence over aesthetics. A visual may appear only when backed by one of:

- an observed runtime event;
- an API response;
- a saved mission or executive memory record;
- a connector health check;
- a validation record;
- a user action;
- a verified artifact path;
- a real Presence event.

No decorative or fake activity is allowed.

## 2. Interface Hierarchy

FusionDesk has one primary command path. The interface should make that path obvious.

### Primary

Primary interface elements receive the most space, contrast, and interaction priority.

- command input and future voice input;
- current mission;
- approval request or verified result;
- active workspace.

The current Command Center follows this direction through the Executive Workspace, Mission Result, Mission Stream, and peripheral Presence column.

### Secondary

Secondary interface elements provide context, recommendations, and specialized office views.

- Executive Offices;
- contextual history;
- recommendations;
- saved runtime records;
- system summaries when relevant.

Secondary elements may be visible, but they must not compete with the primary mission.

### Peripheral

Peripheral interface elements create awareness without demanding focus.

- narrow living Presence system;
- compact status indicators;
- low-noise alerts;
- recent command summaries.

Peripheral elements should remain small, honest, and event-driven.

### Hidden By Default

The following should not appear on the primary screen unless the user opens diagnostics, settings, runtime records, or an incident detail:

- raw telemetry;
- execution traces;
- connector diagnostics;
- model details;
- logs;
- stack internals;
- full session payloads;
- low-level failure traces.

Hidden does not mean unavailable. It means diagnostics should not become the main interface.

## 3. Executive Offices

Executive Offices are contexts inside one operating system. They are not separate applications, separate chatbots, or separate execution paths.

Each office must reuse the existing Executive APIs and runtime evidence. Offices may filter, frame, or explain state, but they must not invent state.

### Executive

Role: primary command and decision workspace.

The Executive office owns the user's command path. It displays the current command, current mission, verified result, approval need, mission stream, Executive metrics, CEO loop, and recent commands.

Expected primary data:

- Executive Command Center response;
- Mission Runtime record;
- runtime proof;
- Judge output;
- memory path;
- approval state;
- Presence events.

### Research Office

Role: capability discovery, source review, comparison, and recommendation.

The Research Office shows capability matrix entries, research findings, source summaries, and proposed acquisition paths. It does not install repositories by itself. It supports the Fusion Law: import capabilities, never repositories.

Expected primary data:

- capability registry;
- research mission output;
- source evidence;
- recommendation status;
- engineering ticket link when produced.

### Design Office

Role: interface planning, visual contract compliance, layout review, and artifact review.

The Design Office is an intended context. If it is not present as a top-level office in the current UI, contributors must not fake one. Design work may live inside Engineering or Research until a real Design Office is implemented.

Expected primary data when implemented:

- design brief;
- affected interface areas;
- relevant sections of this contract;
- accessibility checks;
- responsive checks;
- before/after evidence;
- unresolved design decisions.

### Engineering Office

Role: runtime truth, implementation health, connector status, model orchestration, validation, and developer evidence.

Engineering may show system health, connector health, model orchestrator state, last execution, validation records, and runtime failures. It should avoid becoming the everyday home screen.

Expected primary data:

- `/api/system/health`;
- validation output;
- connector registry state;
- model health;
- last execution result;
- diagnostics incidents.

### TradeMaster

Role: trading-specific review, lessons, memory, and future market-aware execution.

TradeMaster must be labeled according to what is actually connected. If a runner writes deterministic review files but does not use live market data, the UI must say that clearly.

Expected primary data:

- TradeMaster status;
- saved reviews;
- stats;
- lessons;
- approval state for trading actions;
- live market data only when the Polygon or market connector actually participates.

### Memory / Flint

Role: memory visibility, saved mission records, knowledge context, and future second-brain synchronization.

Memory must not imply live Flint or Obsidian sync unless it exists. If the current implementation only writes JSON or markdown memory files, the UI must say that.

Expected primary data:

- mission memory paths;
- executive memory paths;
- saved records;
- recall evidence when memory retrieval is implemented;
- Flint or Obsidian status only when checked.

### Runtime

Role: saved mission records, runtime proof, task state, and verification.

Runtime is not a second command path. Mission creation belongs to the Executive Workspace. Runtime displays what happened after execution.

Expected primary data:

- saved missions;
- runtime steps;
- task status;
- verification status;
- proof paths;
- approval state.

### Operations

Role: local operations, optional model server controls, installed pieces, and device paths.

Operations may show model start/stop controls, local Qwen/MLX health, desktop launcher status, phone URL, phone bridge state, and optional service controls. These controls must be accurately labeled as optional, disabled, partial, or connected.

Expected primary data:

- `/api/status`;
- local model health;
- installed file checks;
- service status;
- LAN URL.

### Settings / Diagnostics

Role: low-level diagnostics, incidents, logs, and configuration visibility.

Settings and Diagnostics are where raw detail belongs. They should stay out of the primary mission surface unless an active warning or failure requires user attention.

Expected primary data:

- diagnostics incidents;
- recovery state;
- validation details;
- logs;
- connector details;
- configuration checks.

## 4. Research Workflow

FusionDesk researches new capabilities through a governed path:

```text
Fusion Executive
-> Research Office
-> Capability Acquisition
-> Executive Recommendation
-> Engineering Ticket
-> Human Approval
```

Rules:

- Research may identify a useful external repo, pattern, paper, workflow, or tool.
- Research must separate capability from repository.
- Capability Acquisition defines what Fusion should learn, not what Fusion should copy.
- Executive Recommendation explains value, risk, owner, execution path, tests, and proof.
- Engineering Ticket describes the native Fusion implementation plan.
- Human Approval is required before installation, external service setup, publishing, spending money, account access, or architecture migration.

The Research Office must never present a studied capability as installed or connected until Engineering has implemented and validated it.

## 5. Visual System

FusionDesk should feel calm, intelligent, peripheral, spatial, organic, precise, and alive but never distracting.

This system is Fusion-native. Do not copy another company's design system.

### Machine-Readable Tokens

These tokens describe the canonical direction. Existing CSS may evolve toward these names over time, but contributors should preserve the values and intent unless a design review changes this contract.

```yaml
fusion_design_tokens:
  color:
    bg_base: "#020712"
    bg_field: "#06152a"
    bg_depth: "#03111f"
    ink_primary: "#eef8ff"
    ink_muted: "#83a9c8"
    cyan_core: "#73efff"
    blue_signal: "#179bff"
    blue_secondary: "#42f5ff"
    green_verified: "#3cffb0"
    amber_waiting: "#ffd166"
    red_failure: "#ff5470"
    line_cyan_soft: "rgba(91, 207, 255, 0.24)"
    panel_base: "rgba(5, 18, 35, 0.72)"
    panel_raised: "rgba(8, 31, 58, 0.84)"
    panel_deep: "rgba(0, 8, 18, 0.62)"

  surface_levels:
    level_0_page:
      usage: "background field"
      value: "radial blue/cyan depth over bg_base"
    level_1_shell:
      usage: "sidebar and global containers"
      value: "rgba(5, 18, 35, 0.90) to rgba(3, 12, 26, 0.72)"
    level_2_panel:
      usage: "office panels and workspace cards"
      value: "panel_base over bg_depth"
    level_3_evidence:
      usage: "proof blocks, mission rows, event rows"
      value: "panel_deep"
    level_4_control:
      usage: "inputs, buttons, route status"
      value: "rgba(1, 8, 18, 0.78)"

  borders:
    hairline: "1px solid rgba(91, 207, 255, 0.24)"
    active: "1px solid rgba(115, 239, 255, 0.72)"
    warning: "1px solid rgba(255, 209, 102, 0.46)"
    failure: "1px solid rgba(255, 84, 112, 0.46)"

  glow_intensity:
    none: "none"
    ambient: "0 0 22px rgba(66, 245, 255, 0.12)"
    active: "0 0 22px rgba(66, 245, 255, 0.42)"
    verified: "0 0 18px rgba(60, 255, 176, 0.65)"
    warning: "0 0 24px rgba(255, 209, 102, 0.26)"
    failure: "0 0 24px rgba(255, 84, 112, 0.28)"
    large_panel: "0 24px 90px rgba(0, 179, 255, 0.22)"

  spacing:
    xs: "4px"
    sm: "8px"
    md: "12px"
    lg: "18px"
    xl: "22px"
    xxl: "28px"

  radius:
    control: "8px"
    panel: "12px"
    sidebar_status: "10px"
    presence_core: "999px"
    badge: "999px"

  typography:
    family_ui: "Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif"
    h1:
      size: "clamp(34px, 5vw, 62px)"
      line_height: "0.98"
      weight: "800"
    h2:
      size: "18px"
      line_height: "1.2"
      weight: "800"
    eyebrow:
      size: "12px"
      transform: "uppercase"
      letter_spacing: "0.08em"
      weight: "800"
    body:
      size: "16px"
      line_height: "1.5"
    small:
      size: "12px"
      line_height: "1.35"
    metric_value:
      size: "24px"
      weight: "800"

  layout:
    sidebar_width: "282px"
    presence_column_width: "340px"
    mini_panel_width: "320px"
    main_padding_desktop: "28px"
    panel_gap: "18px"
    command_textarea_min_height: "98px"
    chat_min_height: "calc(100vh - 168px)"
    proof_max_height: "320px"

  responsive_breakpoints:
    mobile: "0-699px"
    tablet: "700-1023px"
    desktop: "1024-1439px"
    wide: "1440px+"

  responsive_rules:
    mobile:
      shell: "single column"
      sidebar: "top or collapsible"
      presence: "below primary command or compact rail"
      panels: "one column"
    tablet:
      shell: "sidebar may remain if width allows"
      office_grid: "one or two columns"
    desktop:
      shell: "sidebar plus main"
      executive: "workspace column plus narrow presence column"
    wide:
      max_content_behavior: "increase whitespace before increasing density"

  animation:
    hover_transition: "160ms ease"
    presence_pulse: "1800ms ease-in-out"
    toast_visibility: "3600ms"
    spinner_rotation_slow: "12000ms linear"
    spinner_rotation_medium: "7000ms linear"
    spinner_rotation_fast: "4500ms linear"

  motion_policy:
    default: "subtle event-driven motion only"
    reduced_motion: "disable nonessential animation and pulse effects"
```

### Visual Rules

- Background may be spatial, but it must not overpower text or work.
- Panels are work surfaces, not decoration.
- Cards are for repeated items, evidence rows, mission rows, and compact summaries.
- Nested cards should be avoided.
- Glow indicates focus, verified status, warning, failure, or presence state. It is not a generic ornament.
- Text must never overlap or require horizontal scrolling in normal responsive layouts.
- Blue and cyan are the signal field. Green, amber, and red communicate verified, waiting, and failure states. Color must always be paired with text.

## 6. Presence States

The Presence system is the narrow living peripheral layer. It must map to real Presence events or observed runtime state.

Current UI references `/api/presence` and renders a Presence core, current state label, message, and recent events. Future changes must preserve that event-driven model.

### State Contract

| State | Meaning | Required Real Event | Visual Treatment |
| --- | --- | --- | --- |
| idle | Fusion is available and no active mission event is in progress | health/session load or absence of active mission events | quiet core, low ambient glow |
| listening | user input or future voice capture is active | input focus, mic start, or wake capture event | subtle active border; no fake waveform |
| understanding | Fusion is parsing intent or preparing routing | command submitted, route/intent event started | mission core active |
| thinking | planning, seat assignment, or reasoning step is running | seat assignment start, planning event, model start | active pulse tied to request |
| executing | runtime, connector, model, file, or mission step is active | runtime step start or model execution event | active mission pulse |
| waiting_for_approval | Fusion needs human approval before continuing | approval_required event or protected action gate | amber warning treatment |
| responding | verified result is being returned or spoken | final response event, stream done event, spoken response start | active then settle |
| warning | degraded but recoverable condition exists | diagnostic warning, connector unavailable, stale validation | amber treatment |
| failure | execution failed or required proof is missing | error event, failed validation, failed runtime step | red failure treatment |
| disconnected | backend, session, or required service unavailable | failed health/session/presence request | quiet failure or amber disconnected treatment |

Rules:

- No Presence state may be set by timer alone.
- No "thinking" animation may continue after the associated request ends.
- No mission progress may advance without a matching event.
- Presence history should show recent events, not invented narrative.
- Severity must be visible in text as well as color.

## 7. Voice-Ready Behavior

Do not implement voice from this document alone. This section defines future behavior and UI states so current design decisions remain compatible.

Future voice interaction lifecycle:

```text
wake phrase detected
-> listening
-> transcription
-> intent confirmation
-> execution
-> interruption
-> approval
-> spoken response
-> return to idle
```

### Voice State Requirements

- Wake phrase detected: must be backed by an actual wake event.
- Listening: must show capture state and provide a visible stop/cancel action.
- Transcription: must distinguish interim text from confirmed text.
- Intent confirmation: required before risky actions, spending, publishing, account access, trading action, or destructive file changes.
- Execution: must reuse the same Executive command path as typed commands.
- Interruption: user can stop speech, cancel execution where supported, or pause before approval.
- Approval: must be explicit and recorded.
- Spoken response: should speak verified outcomes, approval questions, or concise failure summaries.
- Return to idle: must happen when the actual voice/session event ends.

Voice must not create a second chat system. Voice is an input/output layer for the same Executive path.

## 8. Accessibility

FusionDesk must remain usable without glow, animation, mouse, or color interpretation.

Requirements:

- All interactive controls must be keyboard reachable.
- Focus states must be visible and meet contrast expectations.
- Text contrast must remain readable over spatial backgrounds.
- The interface must support reduced motion.
- Screen-reader labels must describe controls and states, especially icon-only buttons and Presence state.
- Color must never be the only way to communicate status.
- Status text must accompany green, amber, red, pulse, glow, and failure states.
- Inputs must have visible labels.
- Touch targets should be at least 44px high where practical.
- Long paths, model ids, errors, and mission text must wrap.
- Primary command submission must not require pointer interaction.

Recommended implementation checks:

- Tab through the full interface.
- Test narrow mobile width.
- Test reduced motion.
- Test high zoom.
- Verify active, warning, failure, and disconnected statuses are readable as text.

## 9. Forbidden Patterns

The following patterns are explicitly forbidden:

- dense permanent metric walls on the primary screen;
- repeated mission information across multiple panels without a distinct purpose;
- fake progress;
- decorative activity;
- decorative agents or animations that imply work;
- multiple command paths for the same capability;
- separate chat systems;
- raw logs on the primary screen;
- unverified statuses;
- UI components inventing business logic;
- UI components claiming connectors, models, memory, voice, Flint, TradeMaster, or external tools are connected without runtime proof;
- progress bars that are not backed by measurable runtime state;
- "agent working" labels without a real agent or runtime event;
- hidden destructive actions;
- auto-install flows without explicit human approval;
- repository-specific UI modules that bypass Fusion's native offices;
- model or connector details shown as primary content unless the user is in Engineering, Runtime, Operations, or Settings.

## 10. Agent Instructions

Every UI agent must:

1. Read `DESIGN.md` first.
2. Read `docs/FUSION_LAWS.md` and `docs/FUSION_MANIFESTO.md` when changing product behavior, office structure, Presence behavior, command surfaces, or visual hierarchy.
3. Inspect the existing Command Center UI before editing.
4. Reuse existing Executive APIs.
5. Preserve one execution path.
6. Use real Presence events.
7. Provide responsive output.
8. Provide accessible output.
9. Explain any intentional deviation from this contract.
10. Never invent capabilities or status.
11. Never make telemetry decorative.
12. Never move raw logs, connector diagnostics, or model internals into the primary screen without a clear diagnostic reason.
13. Never implement a separate chat system or parallel command path.
14. Keep offices as contexts inside one operating system.
15. Label reference-only, partial, disabled, unavailable, and not-connected capabilities honestly.

### Agent Decision Gate

Before editing UI, answer these questions:

```yaml
ui_change_gate:
  does_this_change_preserve_the_primary_command_path: true_or_false
  does_every_new_visual_map_to_a_real_event: true_or_false
  does_this_add_a_new_runtime_claim: true_or_false
  if_runtime_claim_added_where_is_the_evidence: "file/api/event/test or none"
  does_this_hide_raw_telemetry_by_default: true_or_false
  does_this_improve_primary_or_secondary_hierarchy: true_or_false
  accessibility_checked: true_or_false
  responsive_checked: true_or_false
  deviation_from_design_contract: "none or explanation"
```

If the answer to any required truth question is false, do not ship the UI change.

## 11. Validation Checklist

Use this checklist before finishing any FusionDesk UI change:

- `DESIGN.md` was read first.
- Fusion Laws and Manifesto still agree with the change.
- The user's work remains central.
- The command path remains singular.
- No fake activity was added.
- Every visual status maps to a real event or observed state.
- Raw telemetry stays hidden by default.
- Office context is clear.
- Presence state is event-driven.
- Voice compatibility was preserved.
- The UI is keyboard navigable.
- Focus is visible.
- Reduced motion is respected.
- Color is not the only status channel.
- Mobile layout was considered.
- Any not-connected capability is labeled as not connected.
- No runtime architecture or Executive behavior was redesigned unless explicitly requested.

## 12. Open Design Decisions

These decisions are unresolved and should be handled deliberately:

1. Whether Design Office becomes a top-level office or remains a mode inside Engineering/Research until design workflows have real runtime support.
2. Whether the Presence column should collapse into a bottom rail on mobile or become an expandable side sheet.
3. How future voice wake/listening states should behave on iPhone Safari, desktop Safari, and Chrome without creating a second command system.
4. How much mission history should remain visible before it becomes contextual history rather than primary work.
5. Whether model and connector details should stay in Engineering only or also appear as expandable proof inside Runtime records.
6. What evidence format should be required before a visual artifact is promoted from Runtime proof to Executive result.
7. How Flint/Memory should visually distinguish saved memory, recalled memory, and unverified reference material once live retrieval exists.
