# FusionDesk 2.0 Current Product Analysis

Status: architecture evidence for Design Office mission 001

## Product Truth Reviewed

The current interface is a static HTML, CSS, and JavaScript Command Center served by `dashboard/server.py`. Its primary read model is `ExecutiveView`, which projects persisted command and mission truth without executing work. The canonical command path remains Executive Command Center -> Executive Planner and Router -> Mission Runtime -> Capability Resolver -> RuntimeDispatcher -> Verification and Judge -> Flint.

The analysis is based on the current source contracts, not a proposed visual direction.

## Current Navigation Model

The left sidebar permanently exposes eight destinations: Executive, Engineering, Research, TradeMaster, Memory, Runtime, Operations, and Settings. Several hidden legacy views also remain in the document. On narrow layouts the sidebar becomes a multi-row navigation grid.

This mirrors modules and diagnostics more than user intent. Executive, Research, Runtime, and Engineering each repeat portions of the same mission truth, while Operations and Settings promote system maintenance to peer status with the primary command experience.

## Current Command Experience

The Executive view contains the canonical `executiveForm`; its command enters the Executive Command Center and existing mission path. This is correct and must remain the only primary command path. The form is surrounded by explanatory copy, a five-cell status strip, mission result, timeline, four office panels, Presence, metrics, CEO loop, and recent commands.

What works:

- One canonical Executive command form is visible.
- The interface explicitly names the real execution and verification path.
- Mission, model truth, fallback, and verification states are projected from persisted records.
- Status and approval announcements have semantic live regions.

What is outdated:

- The user must parse the system architecture before directing work.
- The submit label describes implementation machinery rather than the intended outcome.
- The command surface competes with permanent metrics and office summaries.
- A command is visually treated as one panel among many rather than the entry to the operating environment.

## Current Mission Experience

Mission truth appears in the Executive status strip, Mission Result, Mission Timeline, office panels, Runtime Records, Current Mission, Mission Tasks, Saved Missions, Executive Metrics, and Recent Commands. The data is real, but its repetition weakens the center of gravity.

Durable Mission Lifecycle already supplies created, planning, capability resolution, approval, execution, verification, completion, failure, cancellation, pause, and recovery states. It preserves next action, dependencies, evidence, failures, resume points, and memory references. The interface exposes only fragments of that lifecycle at once.

What must remain:

- Current mission identity, durable state, next action, and interruption reason.
- Explicit approval, cancellation, retry, and recovery decisions.
- Runtime step and verification evidence traceable by stable IDs.
- Multiple saved missions and their durable status.

What should change:

- One mission representation should own current state; other surfaces should link to it.
- The timeline should be a task-oriented narrative with evidence disclosure, not a raw event list by default.
- Completed results should remain prominent until acknowledged or replaced.
- Concurrent missions need an explicit switching model instead of a recent-command list plus a separate Runtime page.

## Current Office Experience

Research and Capability appear both as Executive summary panels and separate detail surfaces. Engineering appears as a ticket projection in Executive and as a broad system-health page. The planner already produces Research, Capability, Engineering, and Executive office projections with evidence-backed boundaries.

The offices are valid contexts, but the current navigation treats some as pages and others as embedded cards. The result is ambiguous ownership: an office can look like a destination, a mission stage, or a diagnostic module.

Offices must remain contextual projections over one mission path. They must not become separate command systems or imply work that their runtime evidence does not prove.

## Current Presence Behavior

Presence is correctly renderer-neutral and event-driven. `PresenceEngine` derives state from real command, planner, mission, capability, runtime, approval, verification, and memory events. The interface renders a peripheral state label, core, message, and recent events.

What works:

- Presence does not own mission state.
- No timer is required to invent progress.
- Waiting, failure, disconnected, and verification states have real event sources.

What is outdated:

- Presence is enclosed in another dashboard panel and followed by metrics, CEO loop, and recent commands.
- Its event list competes with the mission timeline.
- The visual core can read as decoration when its relationship to the current mission is not explicit.

Presence should remain persistent and peripheral, but its message should describe the current evidence-backed state and lead to the owning mission or interruption.

## Current Flint Experience

The Memory page describes Flint as a reference or future install and emphasizes an external repository. That presentation is behind the current runtime truth.

`FlintRetrieval` already owns local semantic records, trusted and untrusted state, deterministic relevance ranking, relevance explanations, immutable evidence, provenance, conflicts, and mission indexing. `ExecutiveView` also projects mission memory activity and retrieved record IDs. The current screen does not expose those capabilities.

Flint should become a native verified-memory experience. It must not copy Obsidian, imply external synchronization, or make a graph the default. The primary useful behaviors are relevant context, evidence trails, decisions, conflicts, provenance, and history.

## Current Diagnostics Experience

System health, last execution, connector health, capability access, model orchestration, model server controls, installed pieces, and incident recovery occupy three permanent destinations: Engineering, Operations, and Settings.

The evidence is valuable, but most of it is diagnostic. A user directing normal work should see only a concise actionable warning when health affects a mission. Full connector, model, log, and incident detail belongs in a diagnostic inspector reached from the affected state or system menu.

## Current Mobile Experience

At widths below 980px the shell becomes one column and most grids collapse. Below 560px the eight-item navigation becomes a three-column grid. This prevents horizontal overflow, but it is responsive stacking rather than a mobile product architecture.

Mobile problems:

- Module navigation arrives before the command and current mission.
- Presence, metrics, office summaries, and timeline create a long vertical document.
- Context is removed from adjacency rather than deliberately layered.
- Concurrent mission switching is not designed as a mobile task.

The mobile hierarchy must become command first, current interruption second, active mission third, and context on demand.

## Information Lifecycle Classification

| Information | Class | Authoritative source | Default treatment |
| --- | --- | --- | --- |
| Canonical command entry | permanent | Executive Command Center API | Always reachable, one instance |
| Current mission identity and state | permanent | Mission Lifecycle via Executive View | Primary when a mission exists |
| Current user work or artifact | permanent | Runtime step output and artifact references | Center of active experience |
| Pending approval | transient | Persisted approval status | Interrupts current workflow until resolved |
| Verified result | contextual | Verification Contract and Judge | Primary at completion, then historical |
| Mission next action and blocker | contextual | Mission Lifecycle dependencies and failures | Visible while relevant |
| Active office | contextual | Planner and Executive View office projections | Appears for the mission stage or user task |
| Presence state | permanent | Presence Engine | Quiet peripheral awareness |
| Mission timeline summary | contextual | Persisted progress events | Collapsed summary with drill-down |
| Runtime event detail | inspector-only | Mission progress events and runtime steps | Open from timeline or failure |
| Evidence and provenance | inspector-only | Verification evidence and source records | Open from claim, result, or step |
| Model truth | inspector-only | Mission execution and proof | Visible when a model participated or is questioned |
| Capability truth | contextual | Capability Resolver and Reality Context | Visible for gaps, selection, or audit |
| Research sources and findings | contextual | Research runtime output | Active in research work |
| Engineering ticket | contextual | Verified response and Engineering projection | Active when implementation handoff exists |
| Flint recalled context | contextual | Flint Retrieval | Shown when it affects current reasoning |
| Flint record history | historical | Flint semantic records | Searchable and filterable |
| Mission history | historical | Durable mission store | Searchable mission switcher or archive |
| Executive metrics and CEO loop | diagnostic | Executive command summaries | Hidden unless they answer an operational question |
| Connector and model health | diagnostic | System health and Reality Context | Actionable warning only; full inspector hidden |
| Logs, traces, incidents | diagnostic | Diagnostics and runtime logs | Diagnostics workspace only |
| Local service controls | diagnostic | Operations APIs | Settings or diagnostics only |

## Attention Decisions

### Must Remain Permanent

- One command entry or invocation affordance.
- Current mission or clear idle state.
- The user's active work.
- Compact Fusion Presence.
- A reliable way to switch missions and search history.

### Must Be Contextual

- The office currently responsible for work.
- Approval, blocker, verified result, research evidence, capability gap, or engineering handoff.
- Flint context that materially affects the current mission.

### Must Move Behind Progressive Disclosure

- Full event timelines and runtime steps.
- Evidence payloads, source metadata, model truth, and capability contracts.
- Office history and prior recommendations.
- Mission metrics and aggregate command statistics.

### Should Be Removed From The Product Surface

- Explanatory text that teaches internal class names during routine use.
- Duplicate mission summaries with no distinct decision purpose.
- External Flint installation and repository promotion from the primary memory experience.
- Decorative orbital memory imagery that implies a graph capability.
- Permanent service controls in normal navigation.

### Must Never Appear On The Primary Screen

- Raw logs, stack traces, connector payloads, model registries, and health tables.
- Fake progress, speculative agents, or unverified capability claims.
- Installation commands or repository acquisition calls to action.
- Full system metrics unrelated to the current mission.

## Backend And Data Contracts That Must Remain Unchanged

- `ExecutiveCommandCenter` remains command orchestration owner.
- `ExecutivePlanner` remains non-executing plan and office-projection owner.
- `MissionRuntime` remains the canonical execution coordinator.
- `MissionLifecycle` remains durable mission state, resume, approval, cancellation, and recovery owner.
- `CapabilityResolver` remains capability truth and execution-path owner.
- `RuntimeDispatcher` remains tool, model, connector, browser, and coding dispatch owner.
- `VerificationContract` and Judge remain completion and evidence authorities.
- `FlintRetrieval` remains semantic memory, trust, ranking, provenance, and conflict owner.
- `PresenceEngine` remains renderer-neutral Presence state owner.
- `ExecutiveView` remains the read-only UI projection over persisted truth.
- Existing stable IDs and references for command, plan, mission, step, evidence, memory, and approval must remain traceable.

## Architecture Problem Statement

FusionDesk already has the beginnings of an executive operating system in its backend contracts. Its current interface still presents that system as a collection of modules and panels. FusionDesk 2.0 must choose one mental model that makes command, active work, interruption, evidence, and verified outcome coherent while moving offices and diagnostics into deliberate context.
