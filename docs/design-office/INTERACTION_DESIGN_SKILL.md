# Fusion Interaction Design Skill

## Purpose

Translate executive intent and real runtime events into predictable user interactions without creating a parallel execution path or fictional progress.

## When It Is Invoked

Invoke for command submission, mission progress, approvals, cancellation, recovery, evidence inspection, office switching, notifications, Presence behavior, or any interactive state transition.

## Required Inputs

- Approved product and information architecture
- Presence Engine event map
- Mission lifecycle and Executive View state
- Approval and verification contracts
- Runtime failure and disconnected-state examples
- Keyboard and responsive constraints

## Questions It Must Answer

1. What user action or runtime event enters each state?
2. What can the user do in that state?
3. What evidence is visible?
4. What ends, pauses, retries, or reverses the state?
5. What requires approval?
6. What is announced to assistive technology?
7. What persists after refresh or restart?

## Required Outputs

- State-transition model
- Interaction specification for each primary workflow
- Action, result, cancellation, recovery, and approval behavior
- Keyboard order and focus behavior
- Status announcement rules
- Empty, loading, blocked, failed, disconnected, and recovered states
- Evidence references for every completion state

## Required State Contract

| State | Required evidence |
| --- | --- |
| idle | no active mission plus current health/session truth |
| receiving | command submission or authenticated input event |
| understanding | command interpretation event |
| planning | planner or workflow event |
| researching | research runtime event |
| executing | RuntimeDispatcher step event |
| verifying | verification or Judge event |
| waiting for approval | persisted approval request |
| blocked | structured dependency or policy blocker |
| responding | verified response event |
| complete | completed mission plus accepted verification |
| failed | persisted failure evidence |
| disconnected | failed current connection or health observation |

## Deterministic Checks

- Every state maps to a named real event or persisted record.
- No timer advances mission progress.
- Completion requires accepted verification evidence.
- Approval is never inferred from model text.
- Repeated announcements are suppressed without hiding new state.
- Focus does not jump for ordinary status updates.
- Destructive or sensitive actions remain explicit and reviewable.

## Common Failure Patterns

- Fake loading stages
- Optimistic completion before verification
- Endless "thinking" animation
- Toast-only failures
- Approval prompts without action, risk, or mission identity
- Refresh resetting durable mission truth
- Mouse-only inspection or action

## Forbidden Shortcuts

- Do not call tools from the interaction layer.
- Do not reconstruct execution state from elapsed time.
- Do not make Presence the owner of mission state.
- Do not conceal failure behind generic prose.
- Do not autoplay consequential actions after recovery.

## Evidence Required Before Approval

- Event-to-state matrix
- Transition tests for normal, blocked, approval, failure, and disconnected paths
- Keyboard and announcement specification
- Real API or persisted-record examples
- Browser evidence for all visible states

## Relationship to DESIGN.md

This skill enforces Presence States, Voice-Ready Behavior, Accessibility, and the law that every visual represents a real event.

## Relationship to Existing Design QA Systems

Presence Engine remains the renderer-neutral state source. Component contracts define permitted states. AccessibilityVerifier checks labels and announcements; BrowserRuntime and visual baselines prove rendered state behavior.
