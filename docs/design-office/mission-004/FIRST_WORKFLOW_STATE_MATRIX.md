# Executive Home First Workflow State Matrix

Status: prototype source of truth

## Scenario

```text
Inspect the FusionDesk registry and recommend the next verified capability to build.
```

The prototype uses persisted real records or contract-valid fixtures. It never advances by timer and never invokes tools from the renderer.

| Stage | Entry evidence | Primary work object | Presence label | Available actions | Exit evidence |
| --- | --- | --- | --- | --- | --- |
| Idle | Current health and no selected active event | Recent verified result plus relevant Flint context | Ready | Enter command, select mission, inspect prior evidence | Command submission |
| Command focused | Focus on canonical command field | Intent and explicit constraints | Ready | Edit, submit, cancel edit | Valid submit or validation error |
| Receiving | `command.received` and command ID | Raw intent receipt | Receiving | View command identity | Router interpretation |
| Planning | Plan ID and planner event | Goal, objectives, capability needs, risks, success criteria | Understanding | Inspect assumptions; answer clarification if blocked | Persisted plan or blocker |
| Research | Research runtime event | Question, source count, findings, unknowns, provenance | Working | Inspect sources, cancel mission | Verified findings or research failure |
| Capability Analysis | Capability resolution event | Required path, status, adapter/runtime, gap, fallback, approval | Working | Inspect capability evidence | Selected path, approval request, or blocker |
| Execution | RuntimeDispatcher step event | Active step, runtime, expected result | Working | Pause/cancel when supported; inspect evidence | Step result or failure |
| Verification | Verification request/result or Judge event | Expected versus actual result and evidence list | Working | Inspect proof | Verification terminal state |
| Low-risk approval | Persisted low-risk request | Action, risk, consequence, evidence, expiry | Waiting | Approve, reject, inspect evidence, cancel | Durable decision |
| High-risk approval | Persisted high-risk request | Global decision plane over preserved mission context | Waiting | Approve, reject, inspect, cancel | Authenticated durable decision |
| Verified result | `VERIFIED` result plus Executive response | Concise recommendation, proof, next action, model truth | Responding | Inspect evidence, open Flint, start follow-up command | Response accepted or new intent |
| Partial/review | Partial, unverifiable, or human-review result | Missing proof, uncertainty, safe next action | Waiting | Review, gather evidence, cancel | New verification or human decision |
| Blocked | Structured dependency | Dependency, owner, impact, next setup action | Waiting | Resolve dependency, cancel, select another mission | Dependency resolved or mission cancelled |
| Failed | Persisted failure evidence | Failure class, preserved evidence, retry eligibility | Failed | Retry only when safe, inspect, cancel | Recovery decision |
| Disconnected | Current failed health observation | Persisted mission in read-only mode | Disconnected | Inspect saved evidence, retry connection | Fresh health observation |

## Focus And Announcement Rules

1. Command submission keeps focus stable unless validation fails.
2. Routine phase updates do not move focus.
3. Low-risk approval does not interrupt an unrelated selected mission.
4. High-risk approval receives focus once and returns it to the invoking control.
5. Verified result is announced once after verification; runtime completion alone is insufficient.
6. Failures are announced with reason and safe next action.
7. Selecting a mission updates the work heading before contextual details.

## Model Truth

When a model participates, the result and Model Truth inspector must show requested, selected, and actual model, role, provider, attempts, fallback status, fallback reason, verification, latency, tokens, and cost where known. Unknown values remain explicitly unknown.

## Flint Truth

The result may claim memory only after a successful Flint write and recall/evidence reference. Ranked context shows relevance score, explanation, trust, provenance, and conflicts. Unverified model text is excluded from trusted context.
