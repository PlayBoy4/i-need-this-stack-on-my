# IA Option C: Executive Operating System

## Mental Model

FusionDesk is one continuous operating environment. Gerald's work occupies the center. Fusion exists as a quiet peripheral presence that receives intent, brings the necessary office into context, requests decisions, and returns proof. Missions, offices, evidence, and memory are layers around work rather than pages to visit.

## Why This Architecture Exists

This model most directly expresses "Fusion is a presence, not a program." It avoids module navigation and lets the real command, mission, office, and evidence contracts assemble the environment around the current task. It is not a freeform desktop: spatial regions have fixed roles and deterministic responsive order.

## Spatial Composition

- **Center:** the active work canvas, artifact, source comparison, recommendation, or verified result.
- **Command horizon:** one persistent intent surface at the lower edge or invoked by keyboard.
- **Mission edge:** a compact stack of concurrent missions at the left edge.
- **Fusion Presence:** a narrow living signal at the right edge, tied to real events.
- **Office lens:** a contextual layer adjacent to the work canvas when Research, Capability, Engineering, or Executive context is needed.
- **Inspectors:** evidence, model truth, capability truth, Flint, and diagnostics slide over the edge without displacing the user's work unnecessarily.
- **Interruptions:** approval, blocked, failure, and disconnected states cross the normal hierarchy because they require a decision.

There is no permanent office navigation. A global switcher can explicitly open an office-wide filtered view, but the default environment follows the selected mission and active work.

## Command Surface

The command horizon accepts natural intent and creates an Executive Command. While work is active it remains quiet and can be summoned with focus or keyboard. It cannot directly call a tool. The current mission context is explicit before an instruction can modify, pause, or cancel that mission.

## Central Work Canvas

The canvas renders the work object owned by the current runtime stage:

- plan and success criteria during planning;
- source comparison during research;
- capability path and gaps during capability resolution;
- artifact or bounded change during execution;
- evidence-backed recommendation during response;
- verified result and next action at completion.

The canvas is structured, not infinitely pannable. Spatial continuity means regions retain meaning, not that content can be placed arbitrarily.

## Peripheral Presence And Active Office

Presence indicates the current evidence-backed state with text, restrained state treatment, and a link to the owning event. It never narrates invented progress. The active office appears as a lens only when it has real data or actions. Office transitions are changes in context around the same mission, not page changes.

## Mission Stack And Multiple Missions

The mission edge shows a limited visible stack ordered by required attention, then recency. Approval, blocker, failure, and completion are explicit text states. Selecting a mission restores its canvas and contextual layers. Five concurrent missions remain manageable because only one canvas is active; background execution never forces a switch.

## Evidence, Flint, And Diagnostics Layers

Evidence is claim-linked: selecting a claim opens the exact source, runtime proof, or verification record. Flint is a relationship layer that explains relevant prior context, provenance, conflicts, and decisions. Diagnostics is a separate deep inspector reached from a blocker, system menu, or explicit command. None are permanent center content.

## Approval Interruption

A pending approval forms a clear decision plane between Gerald and the underlying work. It names mission, action, risk, capability, runtime step, evidence, and consequence. The work remains visible enough to preserve context. Approval cannot be inferred from conversation or Presence.

## Desktop Wireframe

```text
+--------------------------------------------------------------------------------+
| FusionDesk                                              Search    System        |
+-----------+----------------------------------------------------+---------------+
| MISSIONS  | MISSION 42 - Improve research workflow             | FUSION        |
| > 42 Run  |                                                    | Researching   |
| ! 17 Appr |               CENTRAL WORK CANVAS                  | source event  |
|   31 Blkd |                                                    |               |
|   09 Done |       source comparison / artifact / result        +---------------+
|           |                                                    | OFFICE LENS   |
| + command |                                                    | Research      |
|           |                                                    | 4 sources     |
+-----------+----------------------------------------------------+---------------+
| Flint context 3 | Evidence 7 | Verify active | Command Fusion...        [Send] |
+--------------------------------------------------------------------------------+
```

## Tablet Wireframe

```text
+----------------------------------------------------------------+
| FusionDesk | Mission 42 v | Researching | Search | System      |
+----------------------------------------------------------------+
| Improve research workflow - Executing                           |
|                                                                |
|                    CENTRAL WORK CANVAS                          |
|                                                                |
+----------------------------------------------------------------+
| Research lens: 4 sources | Flint 3 | Evidence 7                |
+----------------------------------------------------------------+
| Command Fusion...                                        [Send] |
+----------------------------------------------------------------+
```

Mission stack and inspectors become modal side sheets. The office lens becomes a bottom contextual layer that can expand without covering the approval state.

## Mobile Wireframe

```text
+--------------------------------------+
| Fusion | Mission 42 v | Researching  |
+--------------------------------------+
| Improve research workflow            |
| EXECUTING - next: verify sources     |
+--------------------------------------+
|                                      |
|          CENTRAL WORK CANVAS         |
|                                      |
+--------------------------------------+
| Research | Flint 3 | Evidence 7      |
+--------------------------------------+
| Command Fusion...             [Send] |
+--------------------------------------+
```

Mobile is a deterministic linearization of the spatial roles: interruption, mission, work, context, command. It is not a miniature desktop. Presence becomes a text state in the header; its history opens on request.

## Component Map

| Component | Purpose | Required data and runtime owner | Permitted states and user actions | Accessibility and responsive behavior | Evidence and lifecycle |
| --- | --- | --- | --- | --- | --- |
| Environment Frame | Establish fixed spatial roles without owning data | Selected mission and presentation state; `ExecutiveView` is truth source | idle, mission selected, interruption, disconnected; select regions | One main landmark and predictable DOM order regardless of visual placement; linear mobile order | No runtime claims; permanent |
| Command Horizon | Receive intent and preserve one command path | Executive command contract; `ExecutiveCommandCenter` | dormant, focused, draft, submitting, routed, invalid; submit or cancel | Labeled form, keyboard invocation and submit, 44px target; fixed bottom surface on phone | Command ID; permanent |
| Central Work Canvas | Keep Gerald's work central | Active plan, runtime output, artifact, or verified result; canonical runtime owners | idle prompt, planning object, research comparison, artifact, verification hold, result, failure | Main content and first skip target; structured responsive templates, never freeform-only | Mission and object reference; permanent |
| Mission Edge | Surface concurrent durable missions by attention | Mission summaries; `MissionLifecycle` through `ExecutiveView` | active, approval, blocked, paused, recovery, complete, failed; select or filter | Navigation list with text state; modal list on tablet/mobile | Mission ID and last event; permanent desktop, contextual small screens |
| Fusion Presence Edge | Express quiet event-backed intelligence | `PresenceEngine` | canonical Presence states; inspect owning event | Complementary landmark, text state, motion optional; header text on phone | Event ID and source; permanent |
| Context Header | Identify mission, state, next action, and active office | Current mission and planner projection; `ExecutiveView` | all mission states; open mission or next action | Heading and status semantics; compact two-line phone layout | Mission ID and lifecycle source; permanent with mission |
| Office Lens | Bring the required office around current work | Research, capability, engineering, or executive projection | absent, research, capability, engineering, executive, multiple available; expand or switch explicit lens | Named complementary region; bottom sheet on phone; no hover-only content | Projection fields and evidence refs; contextual |
| Plan Object | Make objectives, constraints, risks, and success criteria inspectable | `ExecutivePlanner` plan | proposed, gap, approval needed, handed to mission | Structured headings and lists; collapses only secondary detail | Plan ID and supporting evidence; contextual |
| Research Comparison | Compare sources, findings, unknowns, and provenance | Research runtime output via `ExecutiveView` | query, collecting, findings, conflict, unknown, failed; filter and inspect source | Semantic table or list, mobile cards only for repeated sources | Query/source/finding IDs and hashes; contextual |
| Capability Path | Explain selected ability and unavailable alternatives | `CapabilityResolver` and Reality Context | live, partial, fallback, unavailable, approval; inspect contract | Ordered path with text state; vertical on phone | Capability contract, verification method, last verified; contextual |
| Artifact Stage | Present browser, coding, document, or data artifact | `RuntimeDispatcher` output and mission step | loading only with event, active, changed, tested, verified, failed; inspect or compare | Native content semantics; alternate textual representation; mobile reading mode | Step ID, artifact path/hash, proof; contextual |
| Verification Veil | Prevent unverified output from reading as final | Verification Contract and Judge | verifying, partially verified, failed, requires review, verified | Status region that does not trap focus; result remains labeled | Verification request, evidence, result; transient/contextual |
| Approval Plane | Request explicit protected decision in context | Persisted approval; `MissionLifecycle` | pending, granted, rejected, stale; approve, reject, inspect | Alert dialog or first main region; focus managed and restored | Mission, step, risk, approver; transient |
| Blocker Plane | Explain dependency and safe next action | Lifecycle dependencies and failures | capability, credential, approval, external, policy, runtime failure | Alert by severity; mobile first content | Failure or dependency record; contextual |
| Verified Result Object | Return summary, recommendation, evidence, and next action | Verified response, Verification Contract, Judge | verified, partial, review, failed; inspect, acknowledge, follow up | Clear heading and verification text; linear mobile reading | Verification and evidence references; contextual then historical |
| Evidence Layer | Reveal proof for selected claim or object | Verification evidence, source records, runtime proof | closed, claim, step, source, complete trail; navigate references | Complementary inspector or full-screen sheet; focus return | Immutable evidence IDs and provenance; inspector-only |
| Flint Relationship Layer | Explain relevant memory and relationships | `FlintRetrieval` results and conflicts | none, ranked list, record, decision trail, conflict, optional map | List is canonical; spatial view has equivalent accessible list | Record IDs, score, explanation, trust, evidence; contextual/inspector |
| Model Truth Layer | Expose requested, selected, actual, fallback | `ExecutiveView.model_truth` | not applicable, recorded, not recorded | Definition list, readable without color | Execution and proof fields; inspector-only |
| Global Search Palette | Find missions, artifacts, evidence, commands, and memory | Existing persisted stores through read projections | closed, query, grouped results, empty, error; open canonical object | Dialog search with keyboard navigation | Canonical result IDs; permanent utility |
| Diagnostic Deep Inspector | Diagnose system and capability failures | Health, incidents, registries, logs | healthy, warning, incident, recovering, disconnected | Separate diagnostic landmark; full-screen on phone | Observation source and timestamp; diagnostic |

## Interaction States And Real Evidence

| Experience | Spatial response | Required runtime evidence |
| --- | --- | --- |
| idle | Canvas becomes a quiet command field; mission edge shows resumable or recent verified work | No active mission plus current health observation |
| receiving | Command horizon confirms receipt; a mission identity enters the edge | `command.received` and command ID |
| understanding | Context header reflects interpreted goal; Presence names interpretation | `command.interpreted` or route record |
| planning | Plan object occupies canvas; Executive lens shows decision logic | `planner.started` and persisted plan |
| researching | Research comparison occupies canvas; Research lens exposes question and unknowns | Research event and output |
| executing | Runtime-owned artifact occupies canvas; Presence remains peripheral | RuntimeDispatcher step event |
| browser active | Browser artifact shows visible result; evidence layer carries DOM, AX, URL, or screenshot proof | Browser runtime event and proof reference |
| coding active | Artifact stage shows bounded file scope, patch state, and tests | Coding runtime event and workspace evidence |
| verifying | Verification veil labels result as pending and exposes collected evidence count | Verification or Judge event |
| waiting for approval | Approval plane crosses canvas and command horizon until decision | Persisted pending approval |
| blocked | Blocker plane names dependency and preserves underlying work | Structured dependency or failure |
| responding | Verified Result Object replaces provisional output | Response event plus verification state |
| completed | Result remains central; Presence settles; mission edge marks complete | `mission.completed` plus accepted verification |
| failed | Failure object replaces active work with proof and safe next action | Persisted failure evidence |
| disconnected | Persisted canvas remains readable; command and execution actions disable | Failed current connection observation |
| five concurrent missions | Mission edge orders attention without switching canvas automatically | Five durable mission states and interruptions |
| returning after one week | Environment opens with an attention review: approvals, failures, changed missions, then last canvas | Persisted changes and last selected mission presentation state |

## Flint Experience

Flint appears first as relevant context at the lower edge of the work canvas. The canonical form is a ranked list with relevance score and explanation. Selecting a record opens the relationship layer with provenance, immutable evidence, backlinks, decisions, conflicts, and history. An optional spatial inspection can arrange a bounded set of selected records around the current mission or decision, but position never changes rank, trust, or truth.

Useful relationship tasks:

- Show which prior decisions influenced this recommendation.
- Trace a finding through source, mission, approval, and outcome.
- Compare conflicting verified records without merging them.
- Review how a capability's verification history changed.
- Filter memories by mission, office, evidence state, or time.

The layer closes back to the unchanged work canvas, preserving continuity.

## Strengths

- Most distinctly Fusion and most faithful to the presence-not-program vision.
- Keeps user work central while intelligence and offices remain peripheral.
- Reduces module navigation and repeated dashboard summaries.
- Makes evidence and Flint feel connected to decisions rather than separate destinations.
- Can feel calm, premium, and alive without decorative activity.

## Weaknesses

- Requires the strongest interaction and component discipline.
- Spatial layering can confuse keyboard order, focus, and mobile adaptation if implemented literally.
- Aggregate office work and history are less discoverable than in Option B.
- Users familiar with page navigation may need a clear orientation model.

## Cognitive Model

"My work stays in front of me. Fusion assembles the right intelligence, office, proof, and decision around it."

## Scalability

Scales through object types, contextual lenses, and inspectors rather than destinations. It can support many capabilities without adding navigation. It requires strict limits on simultaneous layers and a robust global search model.

## Risks

- Becoming a decorative sci-fi canvas instead of an operational environment.
- Using spatial novelty where a simple list is more usable.
- Hiding important office or historical functions behind discovery-heavy gestures.
- Creating inaccessible visual order that differs from DOM order.
- Letting contextual layers pile up and recreate a card wall.
