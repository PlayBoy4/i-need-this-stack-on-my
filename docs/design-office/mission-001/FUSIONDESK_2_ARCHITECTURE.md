# FusionDesk 2.0 Provisional Architecture

**STATUS: PROVISIONAL - HUMAN SELECTION REQUIRED**

This blueprint records the Codex recommendation from Design Office mission 001. It is not permission to implement. Gerald must select or revise the architecture before composition, component specification, or interface work begins.

## Product Mental Model

FusionDesk is one continuous Executive operating environment. Gerald's work stays central. Fusion receives intent through one command path, assembles the needed office and capability context around the work, interrupts only for meaningful decisions, verifies outcomes, and preserves trusted memory.

The environment is spatial because regions have stable attention roles, not because users arrange arbitrary windows. It must remain understandable when motion, glow, and visual depth are removed.

## Product Intent

Enable Gerald to direct, observe, approve, and review evidence-backed work without managing FusionDesk's internal modules.

Success means:

- A new command can be issued without choosing a tool or office.
- The current mission, work object, interruption, and next action are immediately clear.
- Every visible activity state traces to persisted runtime evidence.
- Evidence, model truth, capability truth, and diagnostics are reachable but not permanent noise.
- Five concurrent missions remain understandable.
- Mobile preserves command, interruption, mission, work, and proof in that order.

## Navigation

### Default Navigation

- Mission edge: select and review durable missions.
- Global search: find missions, plans, artifacts, evidence, commands, decisions, and Flint records.
- System menu: settings, diagnostics, connection state, and approved service controls.
- Command horizon: create a mission or issue a contextual Executive instruction.

There is no default permanent module or office navigation.

### Secondary Navigation

An explicit office switcher may open aggregate Executive, Research, Engineering, Memory, or Operations views if Gerald selects that behavior. These are read projections and working contexts over existing data. They cannot own command execution.

## Information Hierarchy

1. Pending approval, failure, blocker, or disconnected state requiring Gerald.
2. Selected mission identity, current state, and next action.
3. Active work object or verified result.
4. Active office context and relevant Flint memory.
5. Mission phase summary and background mission awareness.
6. Evidence, model truth, capability truth, history, and provenance.
7. Diagnostics, health details, logs, registries, and service controls.

## Spatial Map

```text
top:       identity, selected mission context, search, system
left:      mission edge and attention queue
center:    active work canvas
right:     Fusion Presence and active office lens
bottom:    relevant Flint/evidence status and command horizon
overlay:   approval, blocker, evidence, truth, history, diagnostics
```

The visual position may adapt by viewport, but the semantic and DOM order remains:

```text
interruption -> mission -> work -> context -> command -> inspectors
```

## Permanent Surfaces

### Central Work Canvas

Purpose: show the current object Gerald is trying to understand, create, compare, approve, or review.

Allowed object templates:

- intent and plan;
- research comparison;
- capability path;
- bounded browser, coding, document, or data artifact;
- verification hold;
- Executive recommendation;
- verified result;
- failure and safe recovery.

The canvas never owns execution or fabricates status.

### Command Horizon

Purpose: accept natural-language intent through the Executive Command Contract. It remains the only command surface. It may become visually quiet during active work but must remain keyboard reachable.

### Mission Edge

Purpose: make concurrent mission identity, interruption, and recovery visible. It shows one selected mission and a compact attention queue. It is persistent on desktop only if Gerald selects that direction; it is a sheet on smaller viewports.

### Fusion Presence

Purpose: provide peripheral awareness of real command, planner, runtime, approval, verification, memory, and connection events. Presence is always understandable as text and never owns mission state.

## Contextual Surfaces

- Active Office Lens: Research, Capability, Engineering, or Executive projection for the selected mission.
- Plan Object: goal, objectives, constraints, risks, gaps, approvals, and success criteria.
- Flint Context: trusted retrieved records with relevance explanation.
- Phase Summary: concise lifecycle phases backed by real events.
- Blocker: unmet capability, credential, approval, external result, policy, or runtime dependency.
- Verified Result: accepted verification, recommendation, next action, and evidence entry.

Contextual surfaces appear only when their owner provides data or a valid empty state is necessary for the task.

## Transient Surfaces

- Approval Plane: explicit protected decision tied to mission and step.
- Connection warning: current failed observation, not stale remembered status.
- Command receipt and validation feedback.
- Verification state announcement.

Transient surfaces persist for as long as the underlying state persists. No timer changes mission state.

## Diagnostic Surfaces

- Evidence inspector.
- Model truth inspector.
- Capability path and registry contract inspector.
- Runtime step and event inspector.
- System health and incident inspector.
- Logs and service-control detail.

Diagnostics are reached through a claim, blocker, failure, system menu, or explicit command. They never become the default center.

## Component Inventory

| Component | Lifecycle | Runtime data owner | Primary responsibility |
| --- | --- | --- | --- |
| Environment Frame | permanent | presentation only, truth from `ExecutiveView` | Stable semantic and spatial order |
| Command Horizon | permanent | `ExecutiveCommandCenter` | One intent entry path |
| Central Work Canvas | permanent | current canonical work owner | User work and verified outcome |
| Mission Edge | permanent/contextual | `MissionLifecycle` | Concurrent mission selection and attention |
| Context Header | permanent with mission | `ExecutiveView` | Goal, state, next action, verification |
| Fusion Presence Edge | permanent | `PresenceEngine` | Peripheral event awareness |
| Active Office Lens | contextual | Planner and `ExecutiveView` projections | Stage-relevant office context |
| Plan Object | contextual | `ExecutivePlanner` | Objectives, risks, gaps, criteria |
| Research Comparison | contextual | research runtime via `ExecutiveView` | Sources, findings, conflicts, unknowns |
| Capability Path | contextual | `CapabilityResolver` | Availability, fallback, dependencies |
| Artifact Stage | contextual | `RuntimeDispatcher` and mission step | Browser, code, document, or data output |
| Verification Veil | transient/contextual | Verification Contract and Judge | Prevent false completion |
| Approval Plane | transient | `MissionLifecycle` | Explicit protected decision |
| Blocker Plane | contextual | Mission dependencies and failures | Explain stop and safe next action |
| Verified Result Object | contextual/historical | Verification Contract, Judge, mission | Evidence-backed response |
| Evidence Layer | inspector-only | verification and runtime owners | Claim-to-proof trace |
| Flint Relationship Layer | contextual/inspector | `FlintRetrieval` | Relevant memory, provenance, conflict, history |
| Model Truth Layer | inspector-only | mission execution and proof | Requested, selected, actual, fallback |
| Global Search Palette | permanent utility | read projections over persisted stores | Canonical object retrieval |
| Diagnostic Deep Inspector | diagnostic | health, Reality Context, incidents | System repair evidence |

Detailed component contracts remain to be written after architecture and composition selection.

## Interaction States

| State | Primary surface | Required evidence | User agency |
| --- | --- | --- | --- |
| idle | Canvas and Command Horizon | no active mission plus health truth | issue command, resume mission, search history |
| receiving | Command Horizon and Mission Edge | `command.received` | cancel draft only if receipt has not entered execution |
| understanding | Context Header and Presence | interpreted command or route record | inspect interpreted intent when available |
| planning | Plan Object | persisted plan and planner events | review constraints and approval requirements |
| researching | Research Comparison | research event and runtime output | inspect sources and unknowns |
| executing | Artifact Stage | RuntimeDispatcher step | inspect current artifact, pause/cancel where supported |
| browser active | Artifact Stage | browser event and visual/DOM evidence | inspect URL and evidence |
| coding active | Artifact Stage | coding event, bounded scope, artifact evidence | inspect patch and validation |
| verifying | Verification Veil | verification or Judge event | inspect collected evidence; no false completion |
| waiting for approval | Approval Plane | persisted pending approval | approve or reject with identity |
| blocked | Blocker Plane | structured dependency or failure | satisfy dependency, cancel, or inspect |
| responding | Verified Result Object | response event plus verification state | review and inspect proof |
| completed | Verified Result Object | completed lifecycle plus accepted verification | acknowledge, follow up, search memory |
| failed | Failure Object in Canvas | persisted failure evidence | inspect, safely retry if allowed, or cancel |
| disconnected | Read-only Canvas and warning | failed current connection observation | inspect persisted work, retry connection |

## Mission Behavior

- Commands create or route into durable missions through the canonical Executive path.
- One mission is selected; background missions cannot steal focus solely because an event occurred.
- Attention ordering prioritizes approval, failure, blocker, recovery, then recent meaningful updates.
- Verified completed steps are not shown as pending and are not rerun on resume.
- Returning after absence begins with an evidence-backed attention review.
- Mission history remains searchable by ID, goal, state, office, date, result, and Flint relationship.

## Office Behavior

- Executive is the intent, decision, recommendation, and approval context.
- Research is the question, source, finding, comparison, and unknown context.
- Capability is the required ability, available path, fallback, dependency, and acquisition context.
- Engineering is the implementation artifact, bounded change, validation, and ticket context.
- Memory is the retrieval, decision, provenance, conflict, and history context.
- Operations is diagnostic and appears only by explicit request or actionable system condition.

Only one office lens is expanded by default. Multiple real office projections may be available, but they do not become a card grid.

## Flint Behavior

- Ranked list is the default view.
- Every result includes record ID, relevance score, relevance explanation, trust, verification state, and provenance.
- Unverified model text cannot appear as trusted semantic memory.
- Conflicts preserve both original records and show a separate conflict record.
- Backlinks connect missions, decisions, evidence, capabilities, and outcomes by stable IDs.
- History shows changes and use without rewriting immutable evidence.
- Filters never silently remove conflicts.
- Optional spatial inspection is bounded to a selected relationship question and has an equivalent list.

Flint remains the only semantic memory owner. The interface cannot assign trust or merge records.

## Presence Behavior

- Presence is derived from named events or current observed state.
- Text always names the state and owning context.
- Motion is optional and nonessential; reduced motion preserves all meaning.
- Presence links to the current mission event, approval, failure, or verification source.
- Presence does not display its own duplicate event feed by default.
- Background mission activity can update the mission edge without changing the selected Presence context unless it requires Gerald.

## Approval Behavior

- Approval includes mission ID, step ID, requested action, risk, capability, runtime, evidence, and consequence.
- Approval is never inferred from model text, a prior similar decision, or Presence.
- Approve and reject remain explicit, keyboard accessible, and recorded with identity.
- Rejection preserves context and moves the mission to the lifecycle-defined safe state.
- A pending approval on another mission creates an attention marker but does not automatically replace current work unless Gerald selects global interruption behavior.

## Evidence Behavior

- Claims and results expose evidence entry points at the point of use.
- Evidence opens filtered to the selected claim, source, artifact, step, or verification result.
- Original evidence remains intact.
- Research evidence includes source identity, URL, retrieval method, freshness, and content hash where available.
- Runtime evidence includes step, runtime, status, output or artifact reference, and verification.
- Model truth always reports requested, selected, actual, fallback status, and fallback reason when a model participated.
- Missing evidence produces unverified or review-required state, never visual completion.

## Responsive Behavior

### Desktop

Center work canvas remains dominant. Mission and Presence edges are narrow. One office lens may share the peripheral region. Inspectors open from the right or as bounded overlays.

### Tablet

Work canvas remains full width. Mission stack and inspectors become side sheets. Presence becomes a compact header state. Office lens becomes a bottom contextual surface.

### Mobile

Order is interruption -> mission -> work -> context -> command. Mission switching, evidence, and Flint use full-screen sheets. No eight-item navigation grid is retained. Command remains reachable without scrolling through diagnostics.

### 200 Percent Zoom

The same mobile-like semantic order applies when available width collapses. No critical information depends on side-by-side placement. Paths and model IDs wrap.

### Reduced Motion

All continuous nonessential animation stops. Presence state uses text, border, and static semantic color. Layer transitions become immediate or minimal. No mission meaning depends on movement.

## Accessibility Requirements

- One main landmark and one canonical command form.
- DOM order follows interruption, mission, work, context, command, inspectors.
- Every edge and layer is reachable without pointer or spatial gestures.
- Focus moves only for explicit dialogs or urgent approval and returns to the invoker.
- State changes use restrained live regions with duplicate announcements suppressed.
- Every control has an accessible name and at least a 44px touch target.
- Status is text plus semantics, never color or glow alone.
- Spatial Flint mode has a complete list alternative.
- Canvas object templates use native headings, lists, tables, links, and controls.
- No horizontal document overflow at supported viewports or zoom.

## Runtime Ownership

| Concern | Canonical owner | Interface responsibility |
| --- | --- | --- |
| command interpretation and orchestration | Executive Command Center, Router, Planner | submit and render returned contract |
| durable mission state and approval | Mission Lifecycle | project state and explicit actions |
| execution coordination | Mission Runtime | never execute from components |
| capability selection and truth | Capability Resolver and Reality Context | explain selected and unavailable paths |
| tool, model, connector, browser, coding execution | RuntimeDispatcher | render output and proof references |
| completion and evidence judgment | Verification Contract and Judge | prevent unverified completion language |
| semantic memory and conflict | Flint Retrieval | retrieve and inspect; never assign trust |
| Presence state | Presence Engine | render text and event-linked treatment |
| UI read model | Executive View | consume projections without reconstructing truth |
| diagnostics | health, incident, and registry APIs | disclose only when relevant or requested |

## Unresolved Decisions

- Whether the mission edge is permanently visible on desktop.
- Whether the command horizon remains visually open during active work.
- Which central work object should be designed first.
- How aggregate office views are invoked.
- Whether approval on a background mission globally interrupts.
- How much lifecycle phase summary is visible by default.
- Whether Flint spatial inspection belongs in the first redesign scope.
- How the last selected canvas state is stored without confusing presentation state with mission truth.
- Whether TradeMaster is a mission/work-object specialization or an explicit aggregate workspace.

## Questions For Gerald

1. Select Option C, Option A, Option B, or request a hybrid before any composition work.
2. If selecting C, approve or reject Option A as the required mission and mobile discipline.
3. Choose the first bounded workflow for composition exploration: research comparison, engineering artifact, or verified recommendation.
4. Choose the default idle center: command invitation, recent verified work, or last selected work.
5. Choose the office discovery method: global search, named switcher, or both.
6. Choose whether the desktop mission edge is persistent or invoked.
7. Choose whether background approvals globally interrupt or only mark the mission edge.
8. Rank calm, spatial presence, mission clarity, emotional impact, and information density for tie-breaking.
9. Decide whether Flint v1 is list and inspector only or includes a later bounded spatial prototype.

No implementation stage may begin until these architecture questions are resolved and Gerald explicitly selects a direction.
