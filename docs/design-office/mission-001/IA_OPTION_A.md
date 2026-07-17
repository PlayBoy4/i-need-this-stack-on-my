# IA Option A: Mission-First

## Mental Model

FusionDesk is a mission director. Gerald opens it to issue a mission, observe the current mission, resolve interruptions, inspect proof, and review outcomes. A mission is the stable object that contains offices, work, evidence, approvals, memory, and history.

## Why This Architecture Exists

The durable Mission Lifecycle is the strongest unifying contract in the current system. Making it the center reduces duplicate summaries, keeps concurrent work understandable, and gives every office and artifact a clear parent.

## Navigation And Attention

- **Primary navigation:** current mission and mission stack.
- **Global utilities:** search, new command, history, and system menu.
- **Persistent:** mission stack, active mission header, work canvas, compact Presence.
- **Contextual:** active office lens, next action, approval, blocker, result, and Flint context.
- **Inspector-only:** evidence, model truth, capability truth, runtime steps, and provenance.
- **Diagnostic:** health and incidents in the system inspector.
- **Historical:** completed missions and decisions in search and archive.

## Mission Intake

Idle mode gives the command composer the center. During active work it becomes a compact global command affordance that can create a new mission or add an instruction to the selected mission only when the command contract supports that relationship. It never calls a tool directly.

## Active Mission Behavior

The mission header shows goal, durable state, next action, verification state, and any interruption. The active mission canvas shows the current user work or verified output. A concise phase rail summarizes planning, capability resolution, execution, verification, and memory; evidence opens in an inspector.

The active office is a contextual lens inside the mission, not a destination. Research shows sources and findings. Capability shows selected and unavailable paths. Engineering shows artifacts, proposed changes, and validation. Executive shows recommendation and decision.

## Approvals And Results

A persisted pending approval interrupts the active mission with action, risk, affected step, evidence, and approve/reject controls. It does not erase the underlying work. A verified result replaces active execution emphasis, provides recommendation and next action, and links to evidence and Flint. Unverified output is labeled and cannot look complete.

## Concurrent Missions

The mission stack supports five or more missions with state, interruption, and last meaningful event. One mission is selected. Approval and failure badges identify missions needing Gerald; active execution alone does not steal focus. Completed missions move to history after acknowledgement.

## Desktop Wireframe

```text
+--------------------------------------------------------------------------------+
| Fusion   Search                              New command        System          |
+------------------+-----------------------------------------+-------------------+
| MISSIONS         | MISSION: Improve research workflow     | FUSION PRESENCE   |
| > Active / 42    | Executing - Research Office            | Researching       |
| ! Approval / 17  | Next: verify source comparison         | Source event link |
|   Blocked / 31   +-----------------------------------------+-------------------+
|   Complete / 09  |                                         | CONTEXT           |
|                  |         ACTIVE MISSION WORK              | Flint: 3 relevant |
| + New mission    | sources / artifact / recommendation     | Blocker: none     |
|                  |                                         |                   |
| History          +-----------------------------------------+-------------------+
|                  | Receive - Plan - Research - Verify - Save | Inspect evidence |
+------------------+-----------------------------------------+-------------------+
| Command Fusion...                                                    [Send]     |
+--------------------------------------------------------------------------------+
```

## Tablet Wireframe

```text
+----------------------------------------------------------------+
| Fusion | Mission 42 v | Search | New | Presence: Researching   |
+----------------------------------------------------------------+
| Improve research workflow - Executing                           |
| Next: verify source comparison                                  |
+----------------------------------------------------------------+
|                                                                |
|                    ACTIVE MISSION WORK                          |
|                                                                |
+----------------------------------------------------------------+
| Phase: Research          [Context] [Evidence] [Missions]        |
+----------------------------------------------------------------+
| Command Fusion...                                        [Send] |
+----------------------------------------------------------------+
```

The mission stack and inspectors are modal side sheets with focus containment and explicit close controls.

## Mobile Wireframe

```text
+--------------------------------------+
| Fusion       Mission 42 v      Search|
| Researching - verified event source  |
+--------------------------------------+
| Improve research workflow            |
| EXECUTING                            |
| Next: verify source comparison       |
+--------------------------------------+
|                                      |
| ACTIVE WORK / CURRENT RESULT         |
|                                      |
+--------------------------------------+
| [Timeline] [Evidence] [Flint]        |
+--------------------------------------+
| Command Fusion...             [Send] |
+--------------------------------------+
```

On approval, the approval decision becomes the first content after the header. On idle, the command composer and recent verified outcomes replace the empty work region.

## Component Map

| Component | Purpose | Required data and runtime owner | Permitted states and user actions | Accessibility and responsive behavior | Evidence and lifecycle |
| --- | --- | --- | --- | --- | --- |
| Fusion Presence Rail | Quiet awareness of current system activity | Presence state and events; `PresenceEngine` | idle, receiving, understanding, planning, researching, executing, verifying, waiting, responding, failed, disconnected; open owning event | Complementary landmark with text status; compact header on tablet/mobile; no meaning depends on motion | Event ID required; permanent |
| Global Command Composer | Enter intent once | Executive command input contract; `ExecutiveCommandCenter` | idle, valid input, submitting, invalid, routed; submit or cancel draft | Labeled form, keyboard submit, 44px controls; bottom dock on mobile | Command ID after receipt; permanent |
| Mission Stack | Switch durable missions and identify interruptions | Mission summaries; `MissionLifecycle` through `ExecutiveView` | active, paused, approval, blocked, complete, failed, recovering; select, filter, acknowledge | Listbox or navigation list with text state; side sheet on tablet/mobile | Mission ID and updated timestamp; permanent |
| Active Mission Header | Establish goal, state, next action, and verification | Current mission summary; `ExecutiveView` | all lifecycle states; open mission details, cancel or pause when allowed | Heading plus status text; sticky compact header on mobile | Mission ID and lifecycle record; permanent |
| Active Mission Canvas | Hold the user's current work, artifact, or result | Runtime outputs and verified response; `MissionRuntime` and `RuntimeDispatcher` | empty, active artifact, blocked, approval-underlay, verified result, failed | Main landmark; reading order before inspectors; single column on mobile | Step, artifact, or verification reference; permanent when mission selected |
| Phase Rail | Summarize mission progression without fake percentage | Timeline phases; persisted progress events via `ExecutiveView` | pending only when planned, active, completed, failed, review; open phase | Ordered list with current-step semantics; horizontal summary becomes compact list on mobile | Source event and timestamp; contextual |
| Active Office Lens | Show the office currently relevant to mission work | Planner and office projections; `ExecutivePlanner` and `ExecutiveView` | research, capability, engineering, executive, none; filter or inspect | Named region; tabs only when multiple real office projections exist; stacked on mobile | Office data must reference mission evidence; contextual |
| Approval Interruption | Obtain explicit human decision | Persisted approval status; `MissionLifecycle` | pending, granted, rejected, stale; approve, reject, inspect risk | Alert dialog or prominent region, focus moved once, action labels include consequence | Mission ID, step ID, approval type, approver; transient |
| Blocker Banner | Explain why work cannot continue | Dependencies and failures; `MissionLifecycle` | credential, capability, approval, external result, policy, failure | `role=status` or alert by severity; no toast-only blocker | Dependency or failure record; contextual |
| Verified Result | Present completion, recommendation, and next action | Verification state, Judge result, verified response; Verification Contract and Judge | verified, partially verified, requires review, failed; inspect, acknowledge, create follow-up | Heading announces result state; details remain readable at zoom | Verification result and evidence IDs; contextual then historical |
| Evidence Inspector | Trace claims to source and proof | Verification evidence, research sources, runtime proof | closed, claim-filtered, step-filtered, full; inspect and copy references | Dialog or complementary region with focus return; full-screen sheet on mobile | Immutable evidence reference; inspector-only |
| Model Truth Inspector | Report requested, selected, actual, and fallback truth | `ExecutiveView.model_truth` | not applicable, recorded, not recorded; inspect attempts | Definition list, never color-only | Mission proof and execution fields; inspector-only |
| Capability Inspector | Explain selected path and missing pieces | Capability resolution; `CapabilityResolver` | live, partial, unavailable, fallback, approval required; inspect contract | Table on desktop, definition rows on mobile | Registry contract and Reality Context timestamp; inspector-only |
| Flint Context Strip | Show memory that materially affected the mission | Retrieval results; `FlintRetrieval` | none, relevant, untrusted excluded, conflict; open record or conflict | List with score and explanation; side sheet on small screens | Record ID, relevance, trust, evidence; contextual |
| Mission History Search | Retrieve completed missions, decisions, and evidence | Durable mission store and Flint records | query, filtered, no results, result; open or compare | Search landmark; result list supports keyboard and readable filtering | Stable record IDs; historical |
| Diagnostics Inspector | Investigate health only when requested or blocking | System health, incidents, connector and model state | healthy, warning, incident, disconnected; scan or inspect | Separate diagnostic landmark; full-screen on mobile | Observation timestamp and source endpoint; diagnostic |

## Interaction States And Real Evidence

| Experience | Visible behavior | Required runtime evidence |
| --- | --- | --- |
| idle | Empty mission canvas yields to central command and recent verified outcomes | No active mission plus current health observation |
| receiving | Composer confirms command receipt and creates mission placeholder | `command.received` and command ID |
| understanding | Mission header says interpreting intent | `command.interpreted` or route record |
| planning | Active office lens shows objectives and constraints | `planner.started` or persisted plan |
| researching | Research lens shows query, provider, sources, and unknowns | `research.*` event or research runtime output |
| executing | Current runtime step occupies phase rail and canvas | RuntimeDispatcher step event and step ID |
| browser active | Canvas shows browser task summary; screenshot or DOM proof remains inspector-only | Browser runtime event and evidence reference |
| coding active | Canvas shows bounded scope, changed artifacts, and test state | Coding runtime event, workspace proof, and artifact references |
| verifying | Result is withheld while verification evidence is collected | `verification.started` or Judge event |
| waiting for approval | Approval interruption becomes first decision | Persisted pending approval with mission and step IDs |
| blocked | Next action names the unmet dependency | Structured dependency or failure record |
| responding | Verified response becomes available and Presence settles | Response event plus verification state |
| completed | Verified result is primary; mission can be acknowledged | `mission.completed` plus accepted verification |
| failed | Failure summary and safe next action replace active work | Persisted mission failure evidence |
| disconnected | Local mission records remain readable; execution actions disable | Failed current health or connection observation |
| five concurrent missions | Mission stack shows one selected mission and interruption badges | Five durable mission summaries with updated states |
| returning after one week | Resume view opens to pending approvals, changed states, and last verified decisions | Persisted mission updates and historical records since last visit |

## Flint Experience

Flint is mission context, not a separate note application. Relevant trusted records appear in the Flint Context Strip only when retrieval explains why they matter. Opening a record reveals relevance score, explanation, provenance, evidence trail, backlinks to missions and decisions, conflicts that preserve both originals, and history. A relationship map is optional inside the inspector when the user asks how multiple mission records connect.

Default Flint views:

- **Current mission context:** ranked records that influenced this mission.
- **Decision trail:** recommendation -> evidence -> approval -> outcome.
- **Conflict view:** both immutable records and the conflict record.
- **History:** filtered verified missions, decisions, and lessons.

No graph appears without a question that relationships answer.

## Strengths

- Highest mission clarity and lowest ambiguity about ownership.
- Maps directly to durable Mission Lifecycle and existing Executive View.
- Handles interruption, recovery, and concurrent work well.
- Mobile adaptation remains straightforward and command-first.
- Progressive disclosure naturally follows mission -> step -> evidence.

## Weaknesses

- Offices can feel subordinate and lose persistent identity.
- Cross-mission research or engineering work requires deliberate aggregate views.
- The product may feel like a sophisticated task manager if the central work canvas is not expressive.

## Cognitive Model

"I direct missions; Fusion moves each mission through the right office and returns proof."

## Scalability

Scales well to many missions through filters, queues, and history. It scales less naturally to open-ended knowledge work that spans missions unless Flint and office aggregate views remain strong.

## Risks

- Turning the mission stack into project-management chrome.
- Overusing timelines as progress theater.
- Treating every interaction as a mission even when a lightweight lookup would suffice.
- Recreating current panel density inside the mission canvas.
