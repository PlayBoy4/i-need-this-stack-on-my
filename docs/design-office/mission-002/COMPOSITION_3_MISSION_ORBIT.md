# Composition 3: Mission Orbit

Status: composition exploration inside the approved Hybrid C/A architecture

## Defining Idea

Mission Orbit places the selected mission at the center of an ordered attention system. Active office, evidence, Flint, Presence, and concurrent missions occupy stable edge positions according to their relationship to the mission. The composition is centered but not radial: there are no planets, circular menus, or decorative orbital paths.

The purpose is immediate mission clarity and fast context switching.

## Emotional Character

- controlled and attentive;
- precise under pressure;
- spatial without theatrical decoration;
- confident in showing one mission as the current center of gravity;
- responsive to interruption without becoming noisy.

## Spatial System

The center has three nested semantic levels:

1. mission identity and concise durable state;
2. active work or verified result;
3. contextual edge bands for active office, evidence, Flint, and next action.

The permanent mission stack stays at the left. Presence occupies the top or right mission boundary as text plus restrained emphasis. The command horizon sits below the selected mission. Inspectors replace the relevant edge band rather than adding layers everywhere.

## Surface Hierarchy

### Permanent Surfaces

- collapsible mission stack;
- selected mission center;
- objective, phase, active office, approval or blocker, evidence count, concise outcome;
- canonical command horizon;
- restrained Presence state;
- office switcher and search.

### Contextual Surfaces

- ordered office band;
- evidence and verification band;
- Flint relationship band;
- full mission inspector;
- aggregate office views reached explicitly.

### Transient Surfaces

- high-risk approval replacing the mission center;
- low-risk approval state in the mission stack and action band;
- blocker or failure replacing the next-action band;
- disconnected state disabling execution actions;
- verification state enclosing provisional output.

## Mission Edge Behavior

The mission stack is wider than Executive Horizon because concurrency is a core strength. Each row includes objective fragment, durable state, and interruption. The selected mission aligns visually with the mission center. Collapse mode keeps text-accessible state marks and a clear expand action.

The stack never sorts by animation or raw event volume. It follows attention priority and user selection. Completed missions settle into history after acknowledgment.

## Command Horizon Behavior

At idle, the command horizon occupies the selected-mission center and creates a new mission. During active work it sits immediately below the mission center and visually recedes. Contextual instructions name the selected mission; the default remains a new Executive command.

## Presence Behavior

Presence communicates direction and phase through the mission boundary: state text, active office, and one restrained semantic edge. It can emphasize the edge nearest the active contextual band, but does not rotate, orbit, or pulse continuously.

Presence always links to the owning event. Reduced motion produces the same hierarchy with static text and keylines.

## Active Office Behavior

The active office owns one ordered band adjacent to the center. Research shows the current question and source state. Capability shows selected path and gaps. Engineering shows current artifact and validation. Executive shows recommendation and next action. The band can expand into a full contextual inspector without changing mission identity.

## Approval Behavior

High-risk approval temporarily becomes the center of gravity and replaces the work object with a decision surface while retaining mission identity. Low-risk approval creates a mission-stack marker and action-band entry. Approval includes risk, consequence, evidence, and explicit actions.

## Result Behavior

A verified result becomes the mission center with a stable verified boundary, concise outcome, recommendation, next action, and evidence count. Recent verified result appears in the idle center when no mission needs attention. Review-required results preserve the uncertainty boundary.

## Evidence Behavior

Evidence is an ordered band attached to the mission result or active work. It begins with count and verification state, then expands to claim-linked sources and runtime proof. The full evidence inspector preserves original records and includes model and capability truth as sections.

## Flint Behavior

Flint is a relationship band showing ranked memories, related missions, decisions, and conflicts. Expanding it opens a linear relationship inspector. The visual relationship to the mission is spatial, but the records remain a ranked accessible list. No freeform map or decorative graph exists.

## Diagnostics Behavior

Diagnostics remain outside the mission orbit until a failure, blocker, or explicit command requires them. They open as a separate inspector and never occupy an edge band during healthy normal work.

## Concurrent-Mission Behavior

This direction makes five concurrent missions most legible. The stack shows which mission is active, waiting, blocked, failed, verified, or recovering. Background missions never alter the selected center unless high-risk approval triggers the global interruption policy. Switching is immediate and restores the selected mission's contextual bands.

## Returning After One Week

The mission stack opens in attention order and the center presents a return summary for the highest-priority changed mission. A compact change band identifies approvals, failures, recoveries, and verified results since the last visit. Gerald can step through changed missions without opening full timelines.

## Desktop Composition

```text
+--------------------------------------------------------------------------------+
| FusionDesk                 Search     Office v     Presence: Verifying    System|
+------------+-------------------------------------------------------------------+
| MISSIONS   | Mission 42 - Improve research workflow                           |
| > 42 Run   | EXECUTING | Research | Evidence 7                                |
| ! 17 Appr  +-------------------------------------------------------------------+
| x 31 Fail  |                                                                   |
| v 09 Done  |                     ACTIVE WORK                                  |
|            |                                                                   |
| + Command  +-------------------------------------------------------------------+
|            | Research: sources 4 | Flint 3 | Verification active              |
+------------+-------------------------------------------------------------------+
| Command Fusion...                                                      [Send]  |
+--------------------------------------------------------------------------------+
```

## Laptop Composition

```text
+------------------------------------------------------------------------+
| Fusion | Mission 42 | Research | Verifying | Office | Search           |
+----------+-------------------------------------------------------------+
| > 42 Run | Objective - EXECUTING - Evidence 7                          |
| ! 17 App +-------------------------------------------------------------+
| x 31 Fail|                                                             |
| v 09 Done|                    ACTIVE WORK                              |
|          |                                                             |
+----------+-------------------------------------------------------------+
| Research 4 | Flint 3 | Verify | Command Fusion...              [Send] |
+------------------------------------------------------------------------+
```

## Tablet Composition

```text
+--------------------------------------------------------------+
| Fusion | Mission 42 v | Verifying | Missions | Search        |
+--------------------------------------------------------------+
| Objective                                                    |
| EXECUTING | Research | Evidence 7                            |
+--------------------------------------------------------------+
|                                                              |
|                    ACTIVE WORK                               |
|                                                              |
+--------------------------------------------------------------+
| Research 4 | Flint 3 | Verification                          |
| Command Fusion...                                     [Send] |
+--------------------------------------------------------------+
```

Mission stack becomes a left sheet. Context bands remain ordered under the work.

## Phone Composition

```text
+----------------------------------------+
| Fusion | Mission 42 v | Verifying      |
+----------------------------------------+
| Objective                              |
| EXECUTING | Research | Evidence 7      |
+----------------------------------------+
|                                        |
|              ACTIVE WORK               |
|                                        |
+----------------------------------------+
| Research 4 | Flint 3 | Verify          |
+----------------------------------------+
| Command Fusion...               [Send] |
+----------------------------------------+
```

The phone preserves the approved deterministic order. High-risk approval replaces active work; low-risk approval appears in the mission picker and contextual action row.

## Keyboard Behavior

- Skip link enters the selected mission work.
- Mission stack supports list navigation and explicit selection.
- Context bands follow work in Tab order and expand from labeled buttons.
- Command focus is reachable by standard Tab order and application shortcut.
- High-risk approval moves focus to its heading; low-risk approval does not steal focus.
- Inspector close returns focus to the invoking band or claim.

## Screen-Reader Order

```text
global interruption -> selected mission heading and durable state -> active work
-> active office band -> evidence and Flint bands -> command form -> mission navigation
-> inspectors
```

The mission stack may be visually left but follows the primary work in screen-reader order to preserve task focus.

## Reduced-Motion Behavior

- mission selection changes immediately without orbiting or sliding;
- Presence boundary is static;
- context-band expansion uses no continuous movement;
- approval and verification rely on text and semantic keylines;
- background mission state changes do not animate.

## Token-Compatible Visual Language

### Typography Hierarchy

Mission objective and concise outcome lead. Durable state and active phase use compact high-contrast labels. Context bands use restrained headings and dense evidence metadata. Large display type is avoided to keep concurrent state legible.

### Scale And Density

Medium-low center density with higher information density in the mission stack and context bands. Stable row heights prevent state changes from shifting the environment.

### Surface Philosophy

The selected mission is one coherent surface, not a card. Context bands are structural regions within it. Repeated mission entries and evidence rows may use compact card-like rows with small radii.

### Depth, Borders, And Lighting

Depth distinguishes selected mission, contextual bands, and inspectors. Borders encode state boundaries rather than every container. Lighting follows the selected mission and active office edge without radial effects.

### Glow Restraint

Glow is limited to Presence and current verified, approval, or failure boundaries. The mission stack does not glow row by row.

### Icon Philosophy

Mission states use icon plus text. Context bands use familiar evidence, memory, office, and verification icons with labels. No circular orbit iconography or decorative symbols.

### State Emphasis

- **Verified truth:** stable green boundary around the result area, verification label, evidence count.
- **Uncertainty:** amber qualification band with explicit missing evidence or review reason.
- **Approval:** centered amber decision surface; high-risk state outranks all other bands.
- **Failure:** red mission boundary, plain failure summary, preserved work, and recovery action.

### Motion Character

Motion is precise and short, used only for user-invoked expansion or real mission selection. Presence changes may use a single transition, never continuous orbit or pulse.

### Negative Space

Negative space protects the center, while edges remain compact enough for fast scanning. The composition uses alignment and containment rather than decorative voids.

## Proposed Token Evolution

No token changes are approved. Later proposals may define:

- mission stack expanded and collapsed widths;
- mission-center maximum width and minimum height;
- contextual band heights and stable row dimensions;
- state-boundary thickness and opacity;
- high-risk approval center treatment;
- phone action-row spacing.

## Reference Abstraction

| Source quality | Fusion-native adaptation | Explicitly rejected |
| --- | --- | --- |
| Apple Pro Apps: deliberate hierarchy | One selected work object with bounded contextual regions | Copied tool palettes, toolbar density, and window arrangements |
| Linear: interaction precision and fast state scanning | Stable mission rows, predictable switching, and concise state labels | Issue tracker composition and priority badge language |
| Obsidian: linked context | Flint relationship band and related mission trail | graph canvas, note-centric navigation, and backlink pane imitation |
| Raycast: command efficiency | Persistent command horizon and searchable mission access | tool launcher model and floating command-only product |
| GitHub mobile: hierarchy and progressive disclosure | Mission-first phone structure, large approval actions, full-screen inspectors | repository tabs, issue cards, and copied mobile chrome |
| Cinematic mission control: peripheral state | Ordered edge awareness around one mission | literal orbit graphics, radar, telemetry, and fake operational motion |

## Strengths

- Best mission clarity and concurrent-mission scanning.
- Strong approval and failure prioritization.
- Most graceful structural reduction to phone.
- Stable information density for daily operation.
- Evidence and Flint remain visibly related to the selected mission.

## Weaknesses

- Centered containment can feel like a large dashboard panel.
- Context bands may accumulate into a status stack.
- Presence is less atmospheric than Executive Horizon.
- The mission metaphor can dominate work that is exploratory or cross-mission.

## Likely Generic Failure Mode

A polished mission-management dashboard with a left queue and central status panel. This happens if the active work object is secondary to mission metadata.

## Likely Usability Failure Mode

Too many contextual bands compress the work area and repeat the same mission state in multiple places.

## What Makes It Distinctly Fusion

The mission is not a ticket; it is the live intersection of intent, office, capability, execution, verification, evidence, and memory. The ordered edge system makes that Executive path legible without exposing its internals as a dashboard.
