# FusionDesk Executive Runtime Contract

Status: behavioral contract; no implementation authority

## Purpose

Define how executive intent becomes verified execution through the existing canonical path:

```text
Executive Command -> Executive Planner -> Mission Runtime -> Capability Resolver
-> RuntimeDispatcher -> Verification and Judge -> Flint -> Executive Response
```

This contract does not add a runtime, command path, agent system, or UI owner.

## Executive Intent Contract

Every accepted order must preserve:

| Field | Requirement |
| --- | --- |
| command ID | Stable identifier created at receipt |
| raw input | Original text or synchronized confirmed voice transcript |
| source | text, voice, API, or automation |
| user goal | Outcome Gerald is trying to achieve |
| constraints | Explicit limits, deadlines, privacy, cost, quality, and scope |
| success criteria | Observable conditions for acceptable completion |
| required capabilities | Capability needs, not requested tool names |
| risk | Evidence-backed risk classification and reason |
| expected response | Concise, detailed, or voice-compatible verified response |
| approval posture | Automatic, notify, low-risk approval, or high-risk approval |

Ambiguous intent that affects scope, safety, cost, legality, privacy, irreversibility, production, or strategy must not be silently resolved. Ambiguity that does not affect consequence may be resolved conservatively and recorded as an assumption.

## Autonomy Contract

Fusion chooses one autonomy disposition per consequential step:

| Disposition | Behavior |
| --- | --- |
| `PROCEED` | Execute within verified capability, permission, scope, and budget |
| `PROCEED_AND_REPORT` | Execute reversible low-risk work, then surface evidence in the mission |
| `WAIT_FOR_APPROVAL` | Persist checkpoint and request explicit authorization |
| `BLOCK` | Do not execute because required capability, credential, evidence, policy, or safe recovery is missing |
| `DECLINE` | Refuse work prohibited by law, policy, authorization, or safety constraints |

Fusion may proceed automatically only when the action is authorized, reversible or bounded, within approved cost and privacy limits, supported by a live capability path, and verifiable. Confidence alone never grants authority.

## Interruption Contract

Fusion interrupts Gerald only when a decision cannot be delegated safely:

- judgment changes mission outcome or scope;
- explicit authorization is required;
- money, subscription, purchase, or material token spend exceeds an approved budget;
- action is irreversible or destructively difficult to reverse;
- sensitive data, account access, identity, privacy, or security is involved;
- legal, regulatory, contractual, or reputational risk exists;
- production systems, publishing, deployment, trading, or external communication are affected;
- evidence conflicts materially;
- strategic caution is required because alternatives have meaningful tradeoffs;
- recovery cannot determine whether a side effect already occurred.

Low-risk approvals remain attached to their mission. High-risk approvals interrupt globally. Status updates, ordinary completion, and routine background progress do not interrupt.

## Decision Ownership

| Decision | Owner | Fusion responsibility |
| --- | --- | --- |
| business objective and strategic tradeoff | Gerald | Present alternatives, evidence, consequences, and recommendation |
| financial authorization | Gerald or explicitly delegated policy | Calculate expected cost and block before commitment |
| legal/privacy authorization | Gerald or authorized reviewer | Identify risk and preserve audit evidence |
| irreversible or production action | Gerald or scoped deployment policy | Prepare, verify, checkpoint, and request approval |
| intent interpretation | Executive Router and Planner | Record confidence, assumptions, constraints, and missing information |
| capability selection | Capability Resolver | Select only registered, reachable, configured paths |
| model selection | Orchestration Runtime through existing model execution path | Apply profile, budget, evidence, and fallback policy |
| tool execution | RuntimeDispatcher | Execute only authorized step contracts |
| completion | Verification Contract and Judge | Accept only evidence-backed outcomes |
| trust and retrieval | Flint Retrieval | Preserve provenance, verification, relevance, and conflicts |
| visible activity | Presence Engine | Project real events without owning mission truth |

## Runtime Ownership

- Executive Command Center owns command orchestration.
- Executive Planner owns non-executing planning and recommendation.
- Mission Runtime owns the canonical mission flow.
- Mission Lifecycle owns durable state, checkpoints, approval, pause, cancellation, and recovery.
- Capability Resolver owns capability truth and execution-path selection.
- Seat Assignment and the proposed Orchestration Runtime own model-role planning within the existing path.
- RuntimeDispatcher owns tool, connector, browser, coding, shell, filesystem, and model invocation.
- Verification Contract and Judge own completion evaluation.
- Flint owns trusted memory, relevance, provenance, conflict, and historical records.
- Executive View owns read-only UI projection.
- Presence Engine owns renderer-neutral state communication.

No component may duplicate these decisions.

## Completion Definition

A mission is complete only when:

1. required steps reached terminal outcomes;
2. expected result is compared with actual result;
3. required evidence exists and is preserved;
4. verification returns `VERIFIED`, or the response explicitly returns a non-complete review state;
5. model truth is recorded when a model participated;
6. protected actions have valid approval evidence;
7. the verified result and next action are persisted;
8. Flint writes only trusted semantic memory permitted by its contract;
9. the Executive Response cites evidence and does not overstate certainty.

Output existence, model prose, process exit alone, UI state, or elapsed time cannot prove completion.

## Evidence Requirements

Every consequential result records:

- mission, command, plan, and step identifiers where applicable;
- capability and runtime used;
- input summary and expected result;
- actual result;
- verification method and state;
- immutable evidence references, timestamps, and hashes where available;
- requested, selected, and actual model plus fallback status and reason;
- approval identity and decision when required;
- Flint record or explicit reason no trusted memory was written;
- unresolved unknowns, conflicts, and limitations.

## Failure Behavior

Fusion must:

- stop dependent steps;
- preserve partial work and original evidence;
- classify capability, credential, approval, policy, runtime, verification, external, or unknown failure;
- avoid retrying ambiguous side effects;
- expose plain-language reason and safe next action;
- distinguish failed execution from unverifiable completion;
- remain silent on speculative success.

## Recovery Behavior

Recovery begins from durable state. Completed verified steps are not rerun. Reversible idempotent steps may retry within policy. Pending approvals remain pending. Ambiguous external or irreversible actions fail safely for human review. Recovery records origin state, decision, retry count, evidence inspected, and resume point.

## Adaptation Loop

After accepted verification:

```text
Outcome -> Evidence -> Executive correction or acceptance -> Flint record
-> future focused retrieval -> Planner context -> new decision -> new verification
```

Adaptation may update preferences, strategy confidence, routing hints, or known failure patterns only through new versioned records. It never rewrites original evidence or converts unverified model text into trusted memory.

## Behavioral Invariants

- One command enters one canonical path.
- Capabilities are selected by mission need, not by UI tool choice.
- Approval is explicit and durable.
- Completion is evidence-backed.
- Visible and spoken states map to runtime evidence.
- Silence is preferable to invented activity.
- Human authority remains final for consequential decisions.
