# FusionDesk Design Office 004: Executive Home Component Specifications

Status: component gate candidate; implementation not authorized by this document

## Approved Product Blueprint

The Executive Home uses Mission Orbit structure, Executive Horizon expression, and bounded Living Desk review patterns. It supports one canonical workflow:

```text
Command -> Planning -> Research or Capability Analysis -> Execution
-> Verification -> Approval or Verified Result
```

The central field is not a card. Diagnostics, raw timelines, model details, and office aggregates remain contextual. Every visible state resolves to `ExecutiveView`, `PresenceEngine`, a durable mission record, a verification result, an approval record, or Flint evidence.

## Composition Regions

| Region | Permanence | Purpose | Source owner |
| --- | --- | --- | --- |
| Mission Edge | Permanent desktop/laptop; sheet on tablet/phone | Select and scan durable missions and low-risk attention | Mission Lifecycle through Executive View |
| Executive Field | Permanent | Show the selected mission objective, active work object, interruption, and verified result | Executive View |
| Context Edge | Contextual | Show one active office, evidence, Flint, or model-truth inspector | Executive View and owning evidence system |
| Presence Line | Permanent but quiet | Communicate evidence-backed readiness and material runtime state | Presence Engine projection |
| Command Horizon | Permanent canonical entry | Accept executive intent only | Executive Command Contract |
| Approval Plane | Transient or contextual by risk | Preserve human authority at a durable checkpoint | Mission Lifecycle approval record |

## Component Catalog

### `ExecutiveShell`

- **Purpose:** Own layout landmarks and responsive ordering only.
- **Inputs:** selected mission ID, active interruption class, viewport class.
- **States:** idle, mission selected, global interruption, degraded.
- **Outputs:** one `main`, mission navigation, contextual inspector region, command region.
- **Forbidden:** routing, mission selection policy, runtime calls, status inference.
- **Accessibility:** skip target, one main landmark, labeled navigation and complementary regions.
- **Responsive:** desktop uses three spatial zones; tablet uses sheets; phone follows interruption, mission, work, context, command.
- **Evidence:** component-contract validation and BrowserRuntime landmark snapshot.

### `MissionEdge`

- **Purpose:** Scan and select durable missions without becoming project management.
- **Inputs:** mission ID, objective, durable state, attention class, updated time, selected state.
- **States:** selected, active, waiting, blocked, failed, completed, recovered, stale.
- **Outputs:** selection event only.
- **Forbidden:** percentages, synthetic progress, auto-switching, raw event feeds.
- **Accessibility:** navigation list; current mission uses `aria-current`; state is text, not color.
- **Responsive:** narrow and collapsible on desktop; full-screen mission sheet on tablet/phone.
- **Evidence:** durable mission record and selected mission ID.

### `MissionTruthHeader`

- **Purpose:** State what Fusion is trying to accomplish and what needs attention.
- **Inputs:** objective, phase, active office, approval or blocker, evidence count, concise outcome.
- **States:** idle, active, waiting, blocked, failed, verified.
- **Forbidden:** inferred progress, duplicated diagnostics, model marketing names as product identity.
- **Accessibility:** heading establishes page task; state updates use restrained status semantics.
- **Responsive:** facts form a readable row on desktop and ordered definition list on phone.
- **Evidence:** selected mission and Executive View projection.

### `ActiveWorkObject`

- **Purpose:** Show the single object currently being planned, researched, executed, verified, or reviewed.
- **Inputs:** phase-specific projection, source IDs, verification state, next action.
- **States:** empty, planning, research, capability analysis, execution, verification, recommendation, failure.
- **Forbidden:** nested cards, multiple simultaneous office panels, unverified output styled as final.
- **Accessibility:** semantic heading structure; tables have captions; long evidence remains selectable.
- **Responsive:** one work object at every viewport; supporting material moves to context sheets.
- **Evidence:** planner record, runtime step, finding, capability resolution, or verification result.

### `CommandHorizon`

- **Purpose:** Provide the only Executive command entry.
- **Inputs:** raw text, source=`text`, constraints supplied by user, availability state.
- **States:** ready, focused, submitting, accepted, invalid, unavailable.
- **Outputs:** Executive Command Contract submission.
- **Forbidden:** direct tool call, office-specific commands, fake listening, implicit execution retry.
- **Accessibility:** persistent label, visible focus, error association, submit target at least 44px.
- **Responsive:** restrained lower-center instrument on desktop; command-first normal-flow control on phone.
- **Evidence:** `command.received` or explicit submission failure.

### `PresenceActivationLine`

- **Purpose:** Communicate readiness and material state without implying a microphone or decorative agent.
- **Inputs:** Presence state, event ID, mission ID, severity, message, evidence reference.
- **States:** quiet, receiving, understanding, working, waiting, responding, failed, disconnected.
- **Outputs:** visual state, text label, restrained announcement intent.
- **Forbidden:** recording implication, timer motion, fake waveform, literal radar sweep, green monitor styling.
- **Accessibility:** adjacent text carries all meaning; line is `aria-hidden`; event history is keyboard reachable.
- **Responsive:** peripheral horizontal line on desktop; compact header line on tablet/phone.
- **Evidence:** Presence event or canonical command readiness.

### `ContextInspector`

- **Purpose:** Reveal exactly one Research, Capability, Evidence, Flint, or Model Truth context.
- **Inputs:** selected lens and its read-only projection.
- **States:** closed, loading from persisted source, populated, empty, stale, failed.
- **Outputs:** lens selection and evidence navigation only.
- **Forbidden:** parallel command entry, business logic, simultaneous inspector wall.
- **Accessibility:** labeled disclosure or dialog/sheet; focus return is deterministic.
- **Responsive:** right edge on wide screens; labeled sheet on tablet/phone.
- **Evidence:** source projection ID and observation time.

### `VerificationResult`

- **Purpose:** Distinguish verified completion from partial, failed, or unverifiable output.
- **Inputs:** expected result, actual result, verification state, confidence, failures, evidence, next action, model truth.
- **States:** verified, partially verified, failed, unverifiable, requires human review.
- **Forbidden:** generic success styling without evidence, hidden fallback, prose-only proof.
- **Accessibility:** state heading and evidence list; status announced once when terminal.
- **Responsive:** readable result document; evidence appendix becomes contextual on phone.
- **Evidence:** Verification Contract result and Judge record.

### `ApprovalDecision`

- **Purpose:** Present the protected action, risk, consequence, evidence, and explicit decision.
- **Inputs:** approval ID, mission and step IDs, class, action, risk, consequence, expiry, evidence, rollback.
- **States:** low-risk waiting, high-risk waiting, approved, rejected, stale, expired.
- **Forbidden:** preselected choice, inferred consent, repeated prompts, UI-owned timeout.
- **Accessibility:** high-risk uses one focused alert dialog; low-risk remains in mission context; actions name consequences.
- **Responsive:** high-risk occupies the decision plane; low-risk stays in selected mission actions.
- **Evidence:** persisted approval request and decision.

### `FlintContext`

- **Purpose:** Show only relevant trusted context and relationships for the selected mission.
- **Inputs:** record ID, relevance score and explanation, trust, provenance, conflicts, related missions.
- **States:** empty, ranked, conflict, superseded, broken reference, privacy filtered.
- **Forbidden:** decorative graph, unverified model text as trusted memory, hidden conflict.
- **Accessibility:** ranked list is canonical; relationship inspector follows it in DOM order.
- **Responsive:** two or three ranked rows on desktop; full inspector sheet on smaller screens.
- **Evidence:** Flint retrieval record and immutable source references.

## Shared Invariants

1. Exactly one `CommandHorizon` exists.
2. Components render decisions made by existing runtime owners; they do not make those decisions.
3. Completion appearance requires accepted verification.
4. Presence state includes a resolvable event or readiness source.
5. Low-risk approval never steals unrelated work; high-risk approval does.
6. Diagnostics remain secondary.
7. Text carries every state without glow, color, or motion.
8. Long real paths, objectives, model IDs, and failures wrap without overlap.

## Shared Token Contract

- Layout uses existing spacing, breakpoint, touch-target, and focus tokens.
- Surfaces use page, control, evidence, and raised-surface tokens by semantic role; components do not introduce private color values.
- Ready and ordinary work remain neutral. Verified, waiting/approval, failure, and disconnected treatments use existing semantic-state tokens only.
- Typography uses existing display, heading, body, label, and evidence roles; viewport width never scales font size directly.
- Hairlines and depth use existing border, shadow, and restrained-glow tokens. Glow cannot carry state alone.
- Presence transitions use existing motion-duration tokens and become immediate under reduced motion.
- Any required token evolution is proposed separately and must pass `DesignTokenValidator` before use.

## Component Questions Before Implementation

For every component, the implementer must answer and record:

1. Which exact persisted field or event supplies each rendered value?
2. What appears when that source is missing, stale, conflicting, or unavailable?
3. Which user action can the component emit, and which existing owner receives it?
4. What claim could this component accidentally fake?
5. What is the keyboard sequence and focus-return target?
6. How does the component reduce structurally at phone width and 200% zoom?
7. Which BrowserRuntime and accessibility evidence proves its permitted states?

## Deterministic Component Gate

- Component contract entries exist before implementation.
- Required data and empty, failure, stale, and disconnected states are represented.
- One command endpoint remains canonical.
- Keyboard order follows mission task order.
- Touch targets use the tokenized minimum.
- No component introduces a second runtime, verification path, memory owner, or approval owner.
