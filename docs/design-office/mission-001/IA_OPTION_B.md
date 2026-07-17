# IA Option B: Workspace-First

## Mental Model

FusionDesk is a suite of persistent Executive workspaces: Executive, Research, Engineering, Memory, and Operations. Missions move through these workspaces while retaining one identity, one command path, and one evidence trail.

## Why This Architecture Exists

Some work is larger than one mission. Research accumulates sources, Engineering accumulates artifacts and validation, and Memory accumulates decisions. Persistent workspaces provide stable tools and filters for those repeated practices without creating separate runtimes.

## Navigation And Workspace Persistence

- **Primary navigation:** Executive, Research, Engineering, Memory, Operations.
- **Persistent across workspaces:** global command, mission continuity bar, compact Presence, search.
- **Workspace state:** selected mission, filters, active artifact, and inspector position persist locally without changing runtime truth.
- **Cross-office context:** mission and artifact IDs travel with navigation; an office never reconstructs state from prose.
- **Diagnostics:** contained within Operations and opened from actionable warnings.

Executive receives intent, shows decisions, and coordinates approvals. Research works with questions, sources, findings, and unknowns. Engineering works with implementation artifacts, runtime evidence, and validation. Memory works with relevant records, decisions, conflicts, and history. Operations owns capability truth, health, and diagnostic repair.

## Command Intake And Mission State

The global composer remains the only command entry. It is prominent in Executive and compact elsewhere. The mission continuity bar always identifies the selected mission, durable state, next action, and active office. A mission switcher can change context without changing workspace.

## Artifacts, Evidence, And Approvals

Artifacts live in their natural workspace but retain mission backlinks. Evidence opens in one shared inspector, filtered to the current claim or artifact. A pending approval appears globally because it can block movement between offices. The approval record shows the originating workspace and step.

## Flint Relationships

Memory is a persistent workspace for cross-mission retrieval, decisions, conflicts, provenance, and filtered views. Other workspaces show small contextual Flint references; they do not duplicate memory logic.

## Desktop Wireframe

```text
+--------------------------------------------------------------------------------+
| Fusion | EXECUTIVE  RESEARCH  ENGINEERING  MEMORY  OPERATIONS | Search | + Cmd |
+--------------------------------------------------------------------------------+
| Mission 42: Improve research workflow | EXECUTING | Research | Next: verify    |
+--------------------------------------------------------------+-----------------+
|                                                              | FUSION PRESENCE |
|                     RESEARCH WORKSPACE                        | Researching     |
| Questions | Sources | Findings | Unknowns                     | Event source    |
|                                                              +-----------------+
|              selected mission artifacts and work             | CONTEXT         |
|                                                              | Flint records   |
|                                                              | Evidence        |
+--------------------------------------------------------------+-----------------+
| Command Fusion...                                                     [Send]    |
+--------------------------------------------------------------------------------+
```

## Tablet Wireframe

```text
+----------------------------------------------------------------+
| Fusion | Executive Research Engineering Memory Ops | + Command |
+----------------------------------------------------------------+
| Mission 42 v | Executing | Research | Presence: Researching    |
+----------------------------------------------------------------+
| RESEARCH WORKSPACE                                             |
| [Questions] [Sources] [Findings]                               |
|                                                                |
| selected work and artifacts                                    |
|                                                                |
+----------------------------------------------------------------+
| [Mission] [Context] [Evidence]                                 |
+----------------------------------------------------------------+
```

The workspace navigation becomes a horizontally scrollable tab list only if every label and selected state remains keyboard accessible. Context and evidence use side sheets.

## Mobile Wireframe

```text
+--------------------------------------+
| Fusion   Research v       + Command  |
| Mission 42 v - Executing             |
+--------------------------------------+
| [Questions] [Sources] [Findings]     |
+--------------------------------------+
|                                      |
| RESEARCH WORK                         |
|                                      |
+--------------------------------------+
| Approval 0 | Evidence 4 | Flint 3    |
+--------------------------------------+
| Presence: Researching                |
+--------------------------------------+
```

Mobile opens to the last relevant workspace only when no approval or failure requires attention. Otherwise the interruption becomes the first screen.

## Component Map

| Component | Purpose | Required data and runtime owner | Permitted states and user actions | Accessibility and responsive behavior | Evidence and lifecycle |
| --- | --- | --- | --- | --- | --- |
| Workspace Navigator | Move among persistent work contexts | Workspace definitions and availability; presentation configuration only | executive, research, engineering, memory, operations; select workspace | Navigation landmark; tabs or links with selected state; compact menu on phone | No runtime claims; permanent |
| Global Command Composer | Enter intent from any workspace | Executive command contract; `ExecutiveCommandCenter` | draft, submitting, routed, invalid; submit or cancel | Labeled form and keyboard submit; compact launcher outside Executive | Command ID; permanent |
| Mission Continuity Bar | Preserve mission identity across workspaces | Mission summary; `MissionLifecycle` through `ExecutiveView` | all durable states; switch mission, open next action | Status text and heading; two-line compact form on mobile | Mission ID and update timestamp; permanent |
| Fusion Presence Edge | Show evidence-backed current activity | `PresenceEngine` state and events | canonical Presence states; open source event | Complementary text region; folds into continuity bar on phone | Event ID; permanent |
| Executive Workspace | Direct, approve, and review missions | Command, plan, recommendation, approval, result; Executive contracts | idle, planning, approval, recommendation, completed, failed | Main landmark; command first on phone | Command, plan, mission, verification references; contextual workspace |
| Research Workspace | Investigate questions and compare sources | Research office projection and runtime output; `ExecutiveView` | empty, researching, findings, unknowns, failed; filter, inspect source | Tabbed subviews with accessible labels; linear sections on phone | Query, source, finding, and retrieval references; contextual workspace |
| Engineering Workspace | Inspect implementation work and validation | Engineering projection, coding runtime, test and artifact proof | no ticket, proposed, active, validating, blocked, complete; inspect artifacts | Artifact list and main work region; phone prioritizes current artifact | Ticket, step, artifact, test, verification references; contextual workspace |
| Memory Workspace | Retrieve and inspect verified memory across missions | `FlintRetrieval` | search, relevant results, conflicts, decision trail, history, empty; filter and inspect | Search plus list by default; optional relationship mode has equivalent list | Record IDs, scores, explanations, provenance; historical workspace |
| Operations Workspace | Inspect capability and system truth | Capability Resolver, Reality Context, health, diagnostics | healthy, degraded, missing capability, incident, disconnected; inspect or run approved diagnostic | Diagnostic landmark, dense tables become definition lists on phone | Observation timestamp, registry and incident IDs; diagnostic workspace |
| Office Subnavigation | Switch task views within one workspace | Real projection fields available for selected mission | only tabs with data or valid empty state; select view | Accessible tablist; wraps to menu at narrow widths | Projection source; contextual |
| Artifact Shelf | Keep workspace artifacts addressable | Runtime artifact records; `RuntimeDispatcher` and mission records | empty, active, verified, failed, stale; open, compare, link | List with type and state; not draggable-only | Artifact path/hash and step ID; contextual |
| Approval Interruption | Resolve protected action globally | Persisted approval; `MissionLifecycle` | pending, granted, rejected, stale; inspect, approve, reject | Alert dialog with focus return; full-screen phone decision | Mission, step, risk, approver evidence; transient |
| Recommendation Surface | Present evidence-backed Executive decision | Planner recommendation and verified response | draft plan, verified recommendation, review required | Heading, summary, alternatives, explicit verification label | Plan and verification IDs; contextual |
| Shared Evidence Inspector | Follow proof across all workspaces | Verification and runtime evidence | closed, claim, artifact, step, source; filter and copy reference | Complementary panel or modal sheet; consistent focus behavior | Immutable evidence IDs; inspector-only |
| Flint Context Module | Show memory relevant to current workspace task | Ranked retrieval result; `FlintRetrieval` | none, relevant, conflict, stale or untrusted label | Compact list, never graph-only | Record, score, explanation, trust; contextual |
| Mission Switcher | Change mission without losing workspace | Durable mission summaries | active, waiting, blocked, complete, failed, recovery; search/select | Dialog with list and status text; full-screen mobile | Mission IDs; historical and contextual |
| Global Search | Find missions, artifacts, evidence, and Flint records | Indexed persisted records from existing owners | query, grouped results, empty, error; open result | Search landmark and keyboard navigation | Result type plus canonical ID; permanent utility |
| Diagnostic Detail | Reveal raw operational evidence on demand | Health, incidents, logs, capability contracts | warning, incident, recovered, disconnected | Separate region; never mixed into product workspace by default | Observation source and time; diagnostic |

## Interaction States And Real Evidence

| Experience | Visible behavior | Required runtime evidence |
| --- | --- | --- |
| idle | Executive workspace foregrounds command; other workspaces show honest empty or history views | No active mission plus current health |
| receiving | Continuity bar creates command identity and routes to Executive | `command.received` |
| understanding | Executive shows interpreted goal and constraints | `command.interpreted` or route decision |
| planning | Executive shows plan; office indicators identify likely handoffs | `planner.started` and plan record |
| researching | Research becomes active and exposes real query/source progress | Research event or runtime output |
| executing | Owning workspace shows current runtime artifact or step | RuntimeDispatcher step event |
| browser active | Research or Engineering shows browser artifact with proof link | Browser event plus DOM, accessibility, or screenshot reference |
| coding active | Engineering shows bounded scope, patch, and validation | Coding runtime event and artifact proof |
| verifying | Workspace locks completion language and shows verification in progress | Verification or Judge event |
| waiting for approval | Global approval interrupts every workspace consistently | Persisted approval request |
| blocked | Continuity bar and owning workspace name dependency and next action | Structured blocker or failure |
| responding | Executive recommendation becomes available; current workspace keeps artifacts | Verified response event |
| completed | Continuity bar marks complete; Executive owns final result | Completed mission plus accepted verification |
| failed | Owning workspace exposes failure summary; evidence inspector has details | Persisted failure evidence |
| disconnected | Read-only persisted artifacts remain; execution controls disable | Failed current connection observation |
| five concurrent missions | Mission switcher changes selected context while preserving workspace | Durable summaries for each mission |
| returning after one week | Executive presents changed missions and decisions; workspace state restores only after urgent items | Persisted updates and saved presentation preferences |

## Flint Experience

Memory is the strongest expression of this option. Its default is a filtered, ranked list of verified records. Record inspection exposes relevance explanation, provenance, evidence, backlinks, conflicts, decisions, and history. Cluster and spatial relationship views are optional modes for a selected question and never replace the ranked list.

Other workspaces receive Flint context through a shared module:

- Research: prior sources, findings, and unresolved conflicts.
- Engineering: prior decisions, failures, and validation lessons.
- Executive: relevant decisions, approvals, and outcomes.
- Operations: prior incidents and capability verification history.

The shared module always links back to the canonical Memory record.

## Strengths

- Strong support for sustained research, engineering, and memory practices.
- Clear homes for cross-mission artifacts and aggregate views.
- Reuses planner office projections without creating execution bypasses.
- Familiar enough for repeated professional use.

## Weaknesses

- Navigation can mirror organizational modules rather than Gerald's immediate goal.
- Mission continuity can weaken when switching workspaces.
- Operations risks becoming a permanent admin-dashboard destination.
- The model is least distinctly Fusion and most likely to resemble generic productivity software.

## Cognitive Model

"I move among Executive offices; each office gives me the right environment for the selected mission."

## Scalability

Scales well as each practice gains richer artifacts and filters. Cross-office relationships remain manageable through stable IDs. It scales poorly if new capabilities automatically become new workspaces.

## Risks

- Creating five mini-products with inconsistent interaction models.
- Adding duplicate command or filtering logic inside offices.
- Losing urgent approvals in workspace depth.
- Turning Operations into the old Engineering, Runtime, and Settings dashboard under one label.
- Copying common SaaS workspace conventions and losing Fusion's peripheral intelligence.
