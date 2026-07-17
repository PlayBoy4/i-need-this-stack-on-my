# FusionDesk Mission Lifecycle Contract

Status: behavioral phase contract over the existing durable Mission Lifecycle

## Purpose

Define the full executive behavior from intent through adaptation without adding a second state machine. The phases below are projections over current command, planner, mission, runtime, verification, and memory records. Durable implementation states remain owned by `MissionLifecycle`.

## Canonical Behavioral Flow

```text
Intent -> Understanding -> Planning -> Research -> Context Acquisition
-> Creation -> Execution -> Verification -> Approval when required
-> Evidence -> Memory -> Adaptation
```

Research, context acquisition, and creation may be skipped only when the plan proves they are unnecessary. Approval may occur before execution, during a protected step, or before accepting a consequential result.

## Phase Contracts

| Phase | Owner | Inputs | Outputs | Permitted transitions | Failure states | Proof requirements | User-visible state | Voice behavior | Flint writes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Intent | Executive Command Contract | Raw text, confirmed transcript, API request, source, timestamp | Command ID, raw input, requested outcome, constraints | Understanding, rejected input | Empty, invalid, unauthorized source | Original input and receipt event | Receiving with source and command identity | Acknowledge only after receipt; do not promise completion | None; raw conversation follows privacy policy, not semantic trust |
| Understanding | Executive Router | Command, known user context, policy | Interpreted goal, intent, confidence, assumptions, required outcomes | Planning, clarification, approval, block | Material ambiguity, unsupported intent, policy conflict | Route decision and extracted constraints | Understanding; show goal and material assumptions | Concise confirmation only when useful; ask one focused clarification if blocked | No trusted semantic write |
| Planning | Executive Planner | Command, Reality Context, focused Flint retrieval, capability catalog | Objectives, dependencies, risks, success criteria, capability requirements | Research, Context Acquisition, Creation, approval, block | Missing context, capability gap, conflicting trusted memory | Plan ID, source references, retrieval results, confidence basis | Planning with objectives and next action | State plan in one sentence; do not narrate hidden reasoning | Versioned plan and decision may be stored untrusted until mission verification |
| Research | Research runtime through Mission Runtime | Research questions, source policy, budget, existing evidence | Sources, findings, unknowns, conflicts | Context Acquisition, Planning revision, approval, block | Provider failure, stale or insufficient sources, contradiction | Query, provider, URL/source ID, retrieval time, content hash, finding support | Researching with question and evidence count | Speak only material finding, blocker, or requested update | Verified sources/findings after verification; preserve conflicts |
| Context Acquisition | Capability Resolver, Reality Context, Flint Retrieval | Required capabilities, system truth, relevant memories, exact artifacts | Selected paths, unavailable paths, relevant records, context budget | Creation, Execution, Planning revision, approval, block | Missing capability, credential, permission, exact source, context limit | Registry contract, reachability, last verified, retrieval score/explanation | Acquiring context; show gaps and fallback | Usually silent; speak only if context gap needs Gerald | Retrieval event and references; no rewrite of recalled records |
| Creation | Owning runtime via RuntimeDispatcher | Plan, exact source material, selected capability, bounded scope | Draft artifact, proposal, structured action payload | Execution, Verification, approval, block | Invalid artifact, scope escape, unsafe proposal, generation failure | Artifact path/hash, input references, runtime proof, model truth if used | Creating with artifact type and scope | Optional brief state; never read unverified content as final | Draft remains untrusted; store only as mission evidence |
| Execution | Mission Runtime and RuntimeDispatcher | Authorized step contract, capability path, inputs, approval if required | Tool/model/connector result, side-effect record, stdout/stderr or artifact proof | Verification, approval, recovery, failure, cancellation | Runtime error, timeout, denied permission, ambiguous side effect | Step ID, runtime, command/action, exit/result, timestamps, evidence | Executing with active step and office | Silent by default; speak interruption or requested milestone | Runtime evidence referenced by mission; not automatically semantic memory |
| Verification | Verification Contract and Judge | Expected result, actual result, evidence, model truth, approval | Verification result, confidence, failure reasons, review requirement | Approval, Evidence, recovery, failure | Missing evidence, conflicting proof, unverifiable output, Judge failure | Verification request/result, evidence list, method, timestamps | Verifying; provisional output cannot look complete | Speak result only after state known; qualify partial/review states | Verified result becomes eligible for indexing |
| Approval | Mission Lifecycle and Gerald | Persisted request, risk, action, evidence, consequences | Granted, rejected, expired, escalated decision | Execution, Verification, cancellation, paused, block | Timeout, identity failure, stale request, rejection | Mission/step IDs, approval type, approver, decision time, reason | Low-risk mission marker or high-risk global interruption | Ask concise decision with action, consequence, and options; then wait | Decision record with provenance; never infer preference from one approval alone |
| Evidence | Verification Contract and owning runtimes | Verification result, source and runtime proof | Preserved evidence package and claim links | Memory, Executive Response, review | Missing immutable source, redaction failure, broken reference | Original records, hashes where available, provenance, model truth | Evidence count and inspector access | Summarize proof, do not read raw payload unless requested | Evidence references become part of trusted record, originals remain intact |
| Memory | Flint Retrieval and mission persistence | Verified outcome, evidence, decision, corrections, privacy policy | Versioned trusted/untrusted records, conflicts, backlinks | Adaptation, completed response | Unverified model text, privacy exclusion, immutable conflict, write failure | Record ID, trust reason, source path, evidence hash | Remembered only when save proof exists | State memory only if it affects next action or Gerald asks | Canonical semantic write with trust and provenance |
| Adaptation | Executive policy using Flint records | Verified outcomes, failures, corrections, preferences, strategies | Versioned routing hint, preference, lesson, supersession or decay record | New Intent only; prior mission remains terminal | Insufficient sample, contradictory outcomes, privacy constraint | Linked source missions, evidence, scope, confidence, effective date | Usually historical; show when adaptation changes recommendation | Silent unless a changed behavior affects Gerald | New record linked to originals; never silent rewrite |

## Durable State Mapping

| Behavioral phase | Existing durable state or record |
| --- | --- |
| Intent and Understanding | Command and route records before or alongside `CREATED` |
| Planning | `PLANNING` |
| Research and Context Acquisition | `PLANNING` or `RESOLVING_CAPABILITIES`, with named events and steps |
| Creation and Execution | `EXECUTING` |
| Verification and Evidence | `VERIFYING` |
| Approval | `WAITING_FOR_APPROVAL` at the protected checkpoint |
| Memory | Verification/memory steps before `COMPLETED` |
| Adaptation | Post-completion Flint records; no reopening of terminal mission |

Paused, recovering, failed, cancelled, and completed remain durable lifecycle states, not behavioral decorations.

## Transition Rules

- No phase transition occurs because time elapsed.
- A phase starts only after its owner records an event or durable object.
- Research or planning may loop when new evidence changes requirements.
- Verification may return to creation/execution only through an explicit new or retry step.
- Approval resumes from its checkpoint and cannot rerun completed verified work.
- Memory failure prevents a claim that adaptation completed, but does not erase verified execution evidence.
- Adaptation creates future context and never mutates the completed mission.

## Voice And Visual Truth

Every spoken and visible phase must include a source event or durable record. Silence is the default for routine transitions. Voice is reserved for receipt, clarification, consequential interruption, requested status, verified result, or meaningful failure.
