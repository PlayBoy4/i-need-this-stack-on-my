# Fusion Design Office Workflow

## Purpose

Govern redesign work as a staged executive process. Codex must reason, compare, obtain approval, implement bounded slices, and prove results. It must never design and implement the entire interface in one unreviewed pass.

## Governing Authority

`DESIGN.md` is the design constitution. Fusion Laws and Manifesto govern architecture. Mission Runtime, Executive View, Presence Engine, Flint, Judge, BrowserRuntime, and Design QA retain their existing ownership.

## Required Sequence

1. **Understand Gerald's intent.** Produce a structured brief with goal, audience, constraints, ambiguity, emotional target, and measurable success.
2. **Inspect real Executive data and constraints.** Read current projections, events, records, component contracts, tokens, and known blockers.
3. **Produce multiple information-architecture alternatives.** Provide at least three materially different structures.
4. **Produce multiple composition directions.** Explore hierarchy and spatial composition without implementation.
5. **Critique and reject weak directions.** Use the Design Critique scorecard and record rejection reasons.
6. **Obtain human selection.** Do not infer selection from silence.
7. **Create an approved product blueprint.** Freeze workflow, attention model, information ownership, and evidence sources.
8. **Create component specifications.** Define data, states, accessibility, responsiveness, tokens, and forbidden fake states.
9. **Implement one bounded workflow at a time.** Preserve the canonical Executive path and avoid unrelated refactors.
10. **Capture browser evidence.** Use BrowserRuntime with real rendered states.
11. **Run accessibility and visual regression.** Include desktop, laptop, tablet, phone, 200% zoom, and reduced motion.
12. **Run deterministic design quality.** Token, component, accessibility, baseline, and design-quality failures block progress.
13. **Run Fable design review.** Treat it as advisory criticism; it cannot override deterministic failures.
14. **Store decisions and rejected alternatives in Flint.** Preserve provenance, rationale, conflicts, and links to evidence.
15. **Continue only after approval.** Begin the next bounded workflow only after the current slice is accepted.

## External Principles Adapted

- **Prompt Master:** structured briefs, ambiguity detection, constraint extraction, and explicit requested outcomes.
- **Superpowers:** brainstorming before implementation, multiple alternatives, rejection of weak directions, and staged review.
- **GSD:** specification discipline, durable context, bounded work units, and measurable completion.
- **Obsidian Skills:** backlinks, linked knowledge, filtered views, evidence trails, and optional spatial inspection.

These are isolated methods only. No external runtime, repository structure, agent framework, or UI is imported.

## Stage Gates

### Brief Gate

- Goal, constraints, ambiguity, success criteria, and emotional target are explicit.
- Unknowns are labeled and sent to Gerald when they affect architecture.

### Blueprint Gate

- At least three information architectures and composition directions were considered.
- Weak directions have written rejection reasons.
- Gerald selected the direction.
- Every permanent region maps to real data.

### Component Gate

- Component contracts define required data, permitted states, accessibility, responsiveness, tokens, and evidence.
- No duplicate command surface or business logic is introduced.

### Implementation Gate

- Scope is one bounded workflow.
- No runtime or interface ownership is duplicated.
- Existing Executive APIs and Presence events are reused.

### Evidence Gate

- Required BrowserRuntime captures exist.
- Accessibility and visual regression pass.
- DesignQualityReview has no deterministic failures.
- Intentional baseline changes have explicit human approval.

### Continuation Gate

- Fable critique is recorded.
- Decisions and rejected alternatives have Flint-ready records.
- Gerald approves continuation.

## Required Design Record

Every design cycle must preserve:

- brief ID and user intent
- alternatives considered
- selected direction
- rejected directions and reasons
- affected workflows and components
- real data and event sources
- accessibility and responsive requirements
- evidence paths and baseline results
- deterministic review result
- advisory Fable review
- approval decision and next bounded scope

## Deterministic Checks

- No implementation begins before human selection.
- No full-interface redesign occurs in one pass.
- No UI state lacks a runtime event or persisted source.
- No approved deterministic failure is present.
- No external repository or second runtime is added.
- Flint remains memory owner; Judge remains review owner.
- BrowserRuntime and Design QA remain proof mechanisms.

## Common Failure Patterns

- Jumping from a verbal request directly to CSS
- Presenting one direction as inevitable
- Implementing all offices simultaneously
- Treating screenshots as proof without accessibility or event truth
- Updating baselines before review
- Recording only the accepted direction and losing rejected reasoning

## Forbidden Shortcuts

- Do not clone or install design repositories.
- Do not create a parallel Design Mission Runtime.
- Do not replace Flint with design files or a note application.
- Do not let Fable approve deterministic failures.
- Do not continue after a failed gate or without human selection.

## Evidence Required Before Approval

The complete design record, current screenshots, accessibility results, visual diffs, deterministic design review, advisory critique, and explicit human decision are required.

## Relationship to DESIGN.md

This workflow is subordinate to `DESIGN.md`. It converts the constitution into a required sequence of decisions, bounded implementation, and proof.

## Relationship to Existing Design QA Systems

The workflow uses the existing token validator, component contracts, BrowserRuntime, AccessibilityVerifier, VisualBaselineManager, DesignQualityReview, Verification Contract, Presence Engine, Judge, and Flint. It creates no duplicate runtime.
