# Fusion Laws

Fusion is governed by architectural laws. These laws exist to keep FusionDesk coherent as it learns from outside systems, absorbs capabilities, and grows into a long-lived executive operating environment.

These laws are not feature promises. They are constraints on how FusionDesk should think, integrate, and evolve.

## Law #1: Import Capabilities, Never Repositories

### Purpose

Fusion studies repositories to extract capabilities. Fusion owns native implementations.

### Reasoning

A repository is a historical container. It carries old assumptions, naming, dependencies, UI habits, runtime choices, and unfinished experiments. FusionDesk should learn from those systems without becoming a pile of imported projects.

The durable asset is the capability: clipping video, assigning seats, auditing a trade thesis, opening a browser, persisting validation state, or routing a mission. Once a capability is accepted into Fusion, it must become native to the Fusion architecture.

### Examples

- Study an external content tool to understand a useful media workflow, then adapt the capability into Fusion's existing runtime path.
- Extract trading doctrine from a standalone project, then store it in Fusion's knowledge system instead of embedding a second trading app.
- Reuse a working algorithm or adapter only after it has a clear owner, tests, and one execution path inside Fusion.

### Tradeoffs

This law slows down raw importing. It rejects the apparent speed of copying whole systems into the tree. The payoff is architectural clarity: Fusion remains one operating system instead of a museum of unrelated repositories.

## Law #2: Telemetry Serves Fusion, Not the User

### Purpose

Telemetry exists to help Fusion understand its own execution state, not to create noise for the user.

### Reasoning

Fusion needs evidence: mission events, runtime results, model selections, validation records, memory activity, failures, and recovery attempts. That evidence is for grounding decisions, audits, and repairs.

Telemetry should not become a dashboard ornament. It should not inflate confidence or pretend that visibility is the same as control.

### Examples

- Mission events should explain what actually happened during execution.
- Validation state should show whether a test result is current, stale, missing, or malformed.
- Runtime errors should identify the failed stage and evidence, not convert failure into generic model prose.

### Tradeoffs

This law rejects performative observability. Some internal state may remain hidden from the main interface until it is useful. Diagnostics stay available, but Fusion should surface only the evidence needed for judgment and action.

## Law #3: Every Visual Represents a Real Event

### Purpose

Visuals must reflect actual Fusion activity.

### Reasoning

A visual system can either build trust or destroy it. If Fusion shows an agent working, a mission progressing, a runtime calling, or an artifact being created, that visual must correspond to a real event from the execution system.

Animation without evidence trains the user to distrust the interface.

### Examples

- A mission graph node should advance only when the runtime emits a matching event.
- A model failover indicator should appear only when a recorded failover occurred.
- An artifact card should exist only when an artifact path and verification proof exist.

### Tradeoffs

This law limits decorative UI. It may make early interfaces quieter. That is acceptable. Fusion should prefer a sparse truthful interface over a lively fictional one.

## Law #4: Voice Is Primary; Visuals Provide Intuition

### Purpose

Fusion should ultimately be directed through natural executive speech, while visuals help the user understand state, risk, and progress.

### Reasoning

Fusion is an executive operating system. Its primary interaction should feel like issuing intent, receiving grounded judgment, and approving action. Visuals are useful for orientation, not for forcing the user to manually assemble workflows.

### Examples

- A user should be able to state a mission in plain language.
- Visuals should show mission state, evidence, approvals, and results.
- Voice output should speak verified outcomes, not unverified drafts.

### Tradeoffs

Voice-first does not mean visual-free. Some work requires inspection. The tradeoff is hierarchy: voice carries intent; visuals provide intuition, context, and proof.

## Law #5: Fusion Owns Orchestration; Runtimes Provide Execution

### Purpose

Fusion controls mission interpretation, workflow, seat assignment, judgment, memory, and proof. Runtimes execute bounded actions.

### Reasoning

Runtimes are replaceable. They may be local tools, browsers, file systems, shell commands, model providers, media engines, or external services. Fusion must not outsource its operating logic to any one runtime.

The runtime answers: "Can this action be executed, and what proof resulted?" Fusion answers: "Should this action happen, how does it fit the mission, and what does it mean?"

### Examples

- OpenRouter may execute a model call, but Fusion owns seat assignment and Judge arbitration.
- The filesystem may create a file, but Fusion owns the workflow step, proof requirements, memory save, and final response.
- A browser adapter may open a URL, but Fusion owns whether that action belongs in the mission.

### Tradeoffs

This law prevents runtime lock-in. It also requires more explicit contracts between Fusion and each runtime. That extra structure is the price of durable orchestration.

## Law #6: Fusion Is a Presence, Not a Program

### Purpose

Fusion should behave like a continuous executive presence rather than a collection of scripts.

### Reasoning

A program starts, performs a task, and exits. A presence remembers, observes, judges, adapts, and returns with context. Fusion should accumulate operational understanding without pretending to know what it cannot prove.

Presence does not mean personality theater. It means continuity, memory, grounded awareness, and disciplined action.

### Examples

- Fusion should know its current repository, validation state, and execution path before auditing itself.
- Fusion should remember mission decisions and recall relevant context later.
- Fusion should separate FACT, INFERENCE, and UNKNOWN when evidence is incomplete.

### Tradeoffs

This law raises the standard for memory and context. It rejects shallow chat behavior. The tradeoff is that Fusion must sometimes say "unknown" instead of improvising an answer.

## Law #7: Inspect Before Integrating

### Purpose

Fusion must inspect existing implementations before creating, importing, or modifying systems.

### Reasoning

Uninspected integration creates duplicates. Duplicates create conflicting truth. Conflicting truth weakens execution.

Fusion must understand current ownership, runtime paths, tests, configuration, and failure modes before changing the architecture.

### Examples

- Inspect the current Mission Runtime before adding a mission type.
- Inspect existing connector registries before adding a connector.
- Inspect dashboard routes before declaring a command path migrated.

### Tradeoffs

Inspection takes time. It can feel slower than immediate implementation. The benefit is that changes fit the system instead of creating parallel systems.

## Law #8: One Capability, One Owner, One Execution Path

### Purpose

Every capability must have one architectural owner and one normal execution path.

### Reasoning

Multiple owners create ambiguity. Multiple execution paths create bypasses. Bypasses make validation, memory, recovery, and user trust unreliable.

Fusion must keep capabilities explicit: where they are defined, who orchestrates them, what runtime executes them, what proof is produced, and how memory records the result.

### Examples

- Normal user commands flow through Executive Command Center, Mission Runtime, Runtime Dispatcher, Judge, and memory.
- Health checks may be diagnostic bypasses, but they must be labeled as such.
- A filesystem task should not sometimes be a model answer and sometimes a real file operation.

### Tradeoffs

This law limits shortcuts. It may require migrating legacy routes before adding new capability. The payoff is operational truth: when Fusion says something executed, there is one path to inspect and verify.
