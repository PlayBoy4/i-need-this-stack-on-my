# Composition 2: Living Desk

Status: composition exploration inside the approved Hybrid C/A architecture

## Defining Idea

Living Desk is a structured executive review surface. The selected mission's active document or artifact remains central while research, evidence, Flint context, engineering material, and decisions appear as bounded supporting folios. The arrangement preserves context across long sessions without turning each capability into a destination.

The desk metaphor describes information relationship and persistence only. There is no skeuomorphic furniture, draggable paper, or freeform stacking.

## Emotional Character

- composed and tactile;
- serious enough for sustained review;
- warm through readable material contrast, not beige decoration;
- intelligent through provenance and relationships;
- quietly responsive to real work state.

## Spatial System

Desktop uses a narrow permanent mission edge, a broad central document stage, and one structured context shelf. The shelf can show the active office's materials as a list or tabbed folio. Evidence and Flint share a relationship inspector because both explain why the central content can be trusted.

The command instrument sits below the selected work object as an executive action surface, visually attached to the current context but still capable of starting a new mission. Supporting material never overlaps the central reading column.

## Surface Hierarchy

### Permanent Surfaces

- narrow collapsible mission edge;
- mission objective, active phase, active office, and concise outcome;
- central active document or artifact;
- canonical command instrument;
- integrated Presence state in the environment header;
- office switcher and search.

### Contextual Surfaces

- active office material shelf;
- source and evidence folio;
- Flint ranked-memory folio;
- decisions and conflicts inspector;
- verification summary;
- aggregate office mode when explicitly opened.

### Transient Surfaces

- high-risk approval review sheet;
- low-risk approval entry in the mission edge and action shelf;
- blocker notice attached to the affected material;
- provisional-result treatment during verification;
- disconnected read-only state.

## Mission Edge Behavior

The edge uses compact mission titles rather than marks alone because Living Desk prioritizes durable context. Each entry shows objective fragment and one state line. Expanded mode provides active office and next action; detailed timelines remain in the mission inspector.

The edge is collapsible on desktop and becomes a full-screen mission index on tablet and phone. Mission selection restores the central document, current contextual folio, and evidence filter without implying that execution restarted.

## Command Horizon Behavior

The command surface behaves like an executive instrument: a labeled intent field with explicit new-mission or selected-mission context. At idle it sits at the center above the most recent verified result. During work it becomes a restrained action bar below the central document.

It never exposes a tool rack. Capability selection remains the resolver's responsibility.

## Presence Behavior

Presence is integrated into the environment header and material state rather than isolated in a widget. The header names the current state and source mission. A subtle edge or surface-depth change may reinforce a real event. The active document never animates merely because Presence changes.

Reduced motion removes all depth transitions and preserves state with text and static semantic treatment.

## Active Office Behavior

The active office owns the contextual shelf, not the center. Research offers questions, sources, findings, and unknowns. Capability offers selected path, alternatives, gaps, and approval. Engineering offers artifacts, changes, tests, and validation. Executive offers recommendation, alternatives, approval state, and next action.

Only one office shelf is open by default. Aggregate office views use the same document and folio composition but filter across missions.

## Approval Behavior

High-risk approval becomes a structured review sheet in the center. It preserves the affected artifact, shows the proposed action and evidence, and places approve and reject after consequences. Low-risk approval becomes an action folio attached to its mission and is visible in the mission edge.

No approval is hidden inside a general activity feed.

## Result Behavior

The result becomes a durable executive brief: concise outcome, recommendation, verification state, evidence references, decision, and next action. The most recent verified brief remains visible in idle mode. Supporting research and evidence stay linked but closed unless requested.

## Evidence Behavior

Evidence appears as a source-and-proof folio aligned with the current claim or document section. Selecting a citation opens immutable evidence, retrieval details, runtime proof, verification, and model truth. Evidence can be compared in a split review mode on desktop, but the canonical reading order remains central work followed by evidence.

## Flint Behavior

Flint V1 is a ranked contextual folio. Each memory shows relevance, explanation, provenance, related missions, decisions, and conflict status. The relationship inspector follows a selected record through missions, decisions, and evidence. It is a structured trail, not a graph canvas.

## Diagnostics Behavior

Diagnostics are treated as a technical appendix. They open from a blocker, failure, explicit command, or system menu. The appendix starts with actionable summary and observed timestamp; logs and registries require further disclosure.

## Concurrent-Mission Behavior

Mission materials persist by mission ID, but only one mission's desk is visible. State changes in background missions update the mission edge. High-risk approvals globally interrupt. Low-risk approvals remain queued. The composition stores presentation selection separately from mission truth.

## Returning After One Week

The center opens an executive return brief with changed missions, pending decisions, new verified results, and relevant Flint records. Selecting an item restores its mission desk. The previous visual folio can be remembered, but current mission truth always overrides stale presentation state.

## Desktop Composition

```text
+--------------------------------------------------------------------------------+
| FusionDesk | Mission 42 / Research / Executing | Presence: Researching | Search|
+------+-----------------------------------------------+-------------------------+
| M42  |                                               | RESEARCH MATERIALS      |
| A17  |             ACTIVE DOCUMENT                   | Questions               |
| B31  |        comparison / artifact / brief          | Sources 4               |
| V09  |                                               | Findings 3              |
|      |                                               | Unknowns 1              |
+------+-----------------------------------------------+-------------------------+
| Flint 3 | Evidence 7 | Decisions 1 | Command Fusion...                [Send]  |
+--------------------------------------------------------------------------------+
```

## Laptop Composition

```text
+------------------------------------------------------------------------+
| Fusion | Mission 42 / Executing | Researching | Office | Search        |
+----+---------------------------------------------+---------------------+
| 42 |                                             | MATERIALS           |
| 17 |          ACTIVE DOCUMENT                    | Sources 4           |
| 31 |                                             | Findings 3          |
| 09 |                                             | Evidence 7          |
+----+---------------------------------------------+---------------------+
| Flint 3 | Command Fusion...                                  [Send]   |
+------------------------------------------------------------------------+
```

The context shelf can collapse to labeled counts to protect reading width.

## Tablet Composition

```text
+--------------------------------------------------------------+
| Fusion | Mission 42 v | Researching | Materials | Search     |
+--------------------------------------------------------------+
| Objective - Executing - Research - Evidence 7                |
+--------------------------------------------------------------+
|                                                              |
|                    ACTIVE DOCUMENT                           |
|                                                              |
+--------------------------------------------------------------+
| [Research materials] [Flint 3] [Evidence 7]                  |
| Command Fusion...                                     [Send] |
+--------------------------------------------------------------+
```

Materials open as a bottom sheet with tabs that reflect only real available projections.

## Phone Composition

```text
+----------------------------------------+
| Fusion | Mission 42 v | Researching    |
+----------------------------------------+
| Objective                              |
| EXECUTING - Research - Evidence 7      |
+----------------------------------------+
|                                        |
|             ACTIVE DOCUMENT            |
|                                        |
+----------------------------------------+
| Materials | Flint 3 | Evidence 7       |
| Command Fusion...               [Send] |
+----------------------------------------+
```

Phone uses a document-first linear flow. Supporting folios are full-screen sheets with a clear return to the reading position.

## Keyboard Behavior

- Skip link enters the active document.
- Command focus is available by application shortcut and normal Tab sequence.
- Mission index and material folios use list or tab semantics, never drag operations.
- Citation links open evidence and preserve the originating reading position.
- Split review has a single predictable focus order, not independent focus traps.
- Approval review moves focus to its heading and returns focus after resolution.

## Screen-Reader Order

```text
global interruption -> mission identity -> active document -> active office materials
-> Flint and evidence references -> command form -> mission navigation -> inspectors
```

Document headings and citations provide structure. Visual layering never changes source order.

## Reduced-Motion Behavior

- material folios open without sliding stacks;
- Presence uses static text and border treatment;
- document changes do not animate as page turns;
- verification and approval changes use status announcements, not motion;
- all context remains available through headings and controls.

## Token-Compatible Visual Language

### Typography Hierarchy

Readable document typography leads: a restrained mission title, strong section headings, comfortable body text, and compact metadata. UI labels remain distinct from result prose. Monospace is restricted to proof values.

### Scale And Density

Medium density supports long-duration use. The central reading surface has a bounded measure; contextual shelves are compact but not compressed. Touch and zoom requirements remain authoritative.

### Surface Philosophy

The central document uses a quiet raised surface only when it represents a real artifact. Contextual materials use grouped rows rather than cards. Evidence blocks use the canonical deep proof surface.

### Depth, Borders, And Lighting

Depth indicates document, supporting material, and inspector order. Hairlines separate folios and citations. Lighting is broad and quiet, never a spotlight effect. The palette remains the approved dark signal field rather than becoming paper-colored.

### Glow Restraint

Glow is limited to focus, Presence state, and verification. Document surfaces and materials do not glow.

### Icon Philosophy

Icons identify document types, source links, relationships, conflicts, and inspectors. Actions use icon plus text unless universally understood. No decorative office symbols.

### State Emphasis

- **Verified truth:** settled document state, green keyline near verification summary, evidence links.
- **Uncertainty:** qualified language, amber citation or margin mark, review-required label.
- **Approval:** structured amber review sheet with explicit consequences.
- **Failure:** red semantic margin, failure evidence appendix, and safe next action.

### Motion Character

Motion resembles material disclosure: short, deliberate, and tied to user invocation or real state. No page-turn, paper shuffle, or ambient desk animation.

### Negative Space

Negative space protects reading rhythm and separates primary document from supporting context. It is less expansive than Executive Horizon but more structured.

## Proposed Token Evolution

No token changes are approved. Later proposals may define:

- document reading measures and vertical rhythm;
- context shelf widths and compact states;
- citation, conflict, and provenance treatments;
- split-review proportions;
- material depth levels that remain compatible with existing surfaces.

## Reference Abstraction

| Source quality | Fusion-native adaptation | Explicitly rejected |
| --- | --- | --- |
| Apple Pro Apps: tool restraint around a work object | Keep the artifact readable and move specialized office material to one shelf | Copied inspector grids, toolbar chrome, and pro-app density |
| Linear: precise transitions and keyboard speed | Fast mission and folio switching with predictable state | Issue lists, shortcut-first exclusion, and copied interaction styling |
| Obsidian: durable thought and backlinks | Flint provenance, related missions, decisions, and conflict trails | Note panes, canvas notes, graph-first navigation, and vault metaphors |
| Raycast: command efficiency | One fast command instrument and searchable object access | App launcher composition and tool-name commands |
| GitHub mobile: readable review hierarchy | Document-first phone flow, large approval actions, expandable evidence | Pull-request page imitation and repository terminology |
| Cinematic mission control: spatial state | Quiet environmental state around the document | telemetry walls, fake activity, and decorative operational overlays |

## Strengths

- Best long-duration reading and executive review experience.
- Strongest evidence, provenance, decision, and Flint relationships.
- Persistent context without permanent office navigation.
- Natural fit for recommendations, research comparisons, and engineering artifacts.

## Weaknesses

- Supporting materials can recreate nested panels or a card wall.
- The desk metaphor may become literal or visually heavy.
- Command and Presence can feel secondary to document review.
- Multiple missions are less immediately scannable than in Mission Orbit.

## Likely Generic Failure Mode

A conventional document workspace with right sidebar, tabs, and cards. This happens if Fusion Presence and the verified mission path do not shape the composition.

## Likely Usability Failure Mode

Context shelves accumulate too many materials and force users to manage the interface instead of reviewing the work.

## What Makes It Distinctly Fusion

Every document is the visible result of an Executive mission, every supporting material explains its provenance or next decision, and Fusion quietly maintains continuity between command, evidence, approval, verification, and memory.
