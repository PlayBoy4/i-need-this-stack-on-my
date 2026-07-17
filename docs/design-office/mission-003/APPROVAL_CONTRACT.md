# FusionDesk Approval Contract

Status: behavioral authorization contract; human authority preserved

## Purpose

Define when Fusion proceeds, waits, interrupts, expires, rejects, or cancels. Approval is a durable runtime decision, not conversational tone, model confidence, UI animation, or inferred consent.

## Automatic Proceed Policy

Fusion may proceed without approval when all are true:

- capability is live, reachable, configured, and permitted;
- action is within Gerald's explicit mission scope;
- action is reversible, read-only, or safely idempotent;
- no sensitive data, external communication, financial commitment, legal exposure, production change, or irreversible side effect exists;
- expected cost and token use are within an approved budget;
- required evidence and verification method are available;
- recovery can determine whether the action occurred;
- no material conflict or strategic choice requires Gerald.

Examples include bounded repository inspection, local read-only research, draft creation without publication, and reversible sandbox validation.

## Approval Classification

| Class | UI behavior | Voice behavior | Execution behavior |
| --- | --- | --- | --- |
| `NONE` | No interruption; evidence appears in mission | Silent unless requested | Proceed |
| `LOW_RISK` | Mission-edge marker and contextual action; unrelated work remains | Notify only if hands-free policy permits or Gerald asks | Persist checkpoint and wait |
| `HIGH_RISK` | Global approval plane becomes center of gravity | Concise explicit request, then silence | Stop affected and dependent work |
| `PROHIBITED` | Clear refusal and reason | Brief refusal | Never execute |

## When Approval Is Required

### Financial Authorization

Required before purchases, subscriptions, paid provisioning, trading orders, budget increases, or model/tool spending above configured thresholds. Request includes exact or bounded amount, currency, recurring status, provider, refund/reversal limits, and purpose.

### Legal And Privacy Authorization

Required before transmitting sensitive data, accepting terms, changing data retention, accessing protected accounts, using personal identity, or taking action with legal, compliance, contractual, or reputational implications. Request identifies data classes, destination, retention, and known uncertainty.

### Irreversible Actions

Required before destructive deletion, overwrite without recovery, credential rotation, publication, account closure, external message send, or side effects that cannot be proven reversible. A tested rollback or backup reduces risk but does not eliminate required authority.

### Production Actions

Required before deployment, production configuration change, database migration, public release, live automation activation, or changes affecting users. Request includes environment, change set, validation, rollback, blast radius, and monitoring plan.

### Strategic Judgment

Required when alternatives materially affect product direction, brand, business priority, architecture, risk posture, or resource commitment. Fusion provides recommendation, alternatives, evidence, and consequences without choosing silently.

### Conflicting Or Insufficient Evidence

Required when verified evidence conflicts and the mission can continue only by choosing an interpretation, or when a consequential claim remains partially verified.

## Low-Risk Approval Behavior

- Persist request against mission and step.
- Mark mission edge with action and risk label.
- Do not replace the selected unrelated mission.
- Show action, reason, evidence count, consequence, expiry, and approve/reject controls.
- Do not announce repeatedly.
- Resume only the protected checkpoint after approval.

## High-Risk Global Interruption

- Stop affected and dependent execution.
- Place approval decision before normal work.
- Preserve underlying mission context.
- Identify mission, step, capability, runtime, exact action, risk, cost, evidence, consequence, and rollback.
- Require authenticated approver identity when available.
- Provide approve, reject, inspect evidence, and cancel mission actions.
- Never use a preselected approval choice.

## Timeout Behavior

Every approval request defines an expiry policy. On timeout:

- default is no action;
- mission remains waiting, pauses, or cancels according to explicit policy;
- no protected action executes;
- stale approval cannot be applied to changed inputs;
- timeout event and next action are persisted;
- high-risk requests may notify once through an approved channel, then remain silent.

An external scheduler is required for time-based cancellation; UI timers cannot own timeout truth.

## Rejected Approval Behavior

- Persist rejected state, approver, time, and optional reason.
- Cancel or replan the protected branch according to mission policy.
- Do not repeatedly ask the same approval without materially changed evidence.
- Preserve completed verified steps and original evidence.
- Offer safe alternatives only when they do not bypass Gerald's decision.
- Do not learn a global preference from a single rejection.

## Staleness And Reauthorization

Approval becomes stale when action inputs, target, cost, risk, capability, runtime, evidence, or relevant environment changes. Stale approvals require a new request linked to the prior decision.

## Audit Evidence

Every approval record includes:

- request and decision IDs;
- command, mission, and step IDs;
- approval class and risk reason;
- exact action and bounded scope;
- capability and runtime;
- cost or financial exposure;
- affected data and destination;
- evidence and verification references;
- requested, selected, and actual model if model advice shaped the request;
- requester and approver identities;
- created, decided, and expiry times;
- decision, reason, and resulting state transition;
- rollback or cancellation result.

## Accessibility And Voice

Approval state is text plus semantic role, never color alone. High-risk approval receives focus once. Controls meet touch requirements and name consequences. Voice requests are concise, include the action and risk, and wait for an explicit unambiguous response. Voice ambiguity falls back to visual confirmation or no action.
