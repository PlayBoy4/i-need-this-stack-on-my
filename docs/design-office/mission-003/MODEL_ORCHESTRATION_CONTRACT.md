# FusionDesk Model Orchestration Contract

Status: proposed behavioral contract over the existing model, seat, runtime, and verification path

## Purpose

Define intentional model selection, context use, parallel work, synthesis, fallback, and truth reporting. The Orchestration Runtime is a policy and coordination layer inside the canonical Mission Runtime path. It does not bypass Seat Assignment, RuntimeDispatcher, model connectors, Verification Contract, Judge, or Flint.

## Ownership

- Executive Planner defines mission quality, risk, evidence, and success needs.
- Capability Resolver proves model and connector paths are available.
- Orchestration Runtime decomposes model work and selects role profiles.
- Seat Assignment applies model-role scoring and configured preferences.
- RuntimeDispatcher invokes the selected model connector.
- Model connector records actual provider/model response.
- Verification Contract validates model truth and expected evidence.
- Judge evaluates synthesis and completion without approving its own missing proof.
- Flint supplies focused trusted context and stores only verified outcomes.

## Routing Principles

1. Quality requirements are hard constraints before cost optimization.
2. A model is eligible only if its connector, credentials, status, context, privacy, input form, and required capability are proven.
3. Use the smallest sufficient context, not all available context.
4. Use exact text for precision-critical work.
5. Decompose work when different models or evidence methods have distinct strengths.
6. Parallelize only independent bounded tasks with an explicit synthesis contract.
7. Verification remains separate from generation.
8. Every fallback is visible in model truth.

## Proposed Model Panel Profile

The current profile registry includes strength, speed, cost, context, reliability, and preferred-use fields. The proposed profile extends it without claiming values until measured.

```json
{
  "profile_version": "proposed-1",
  "model_id": "provider/model",
  "provider": "provider_id",
  "status": "LIVE|PARTIAL|REGISTERED_ONLY|DISABLED|UNKNOWN",
  "strengths": ["reasoning", "coding"],
  "weaknesses": ["unverified limitation"],
  "reasoning": {"score": 0, "evidence": []},
  "coding": {"score": 0, "evidence": []},
  "vision": {"score": 0, "supported_inputs": [], "evidence": []},
  "research": {"score": 0, "evidence": []},
  "context_window": {"tokens": null, "verified_at": null},
  "preferred_input_form": ["exact_text", "structured_json"],
  "latency_class": "low|balanced|high|unknown",
  "cost_class": "cheap|balanced|premium|unknown",
  "privacy_class": "local|remote_private|remote_standard|unknown",
  "local_or_remote": "local|remote|unknown",
  "routing_hints": ["bounded coding review"],
  "prohibited_task_classes": ["unverified exact-text transformation"],
  "verification_requirements": ["model truth", "judge evidence"],
  "connector_id": "connector",
  "credentials_required": [],
  "last_verified": null,
  "source_evidence": []
}
```

Scores without benchmark, runtime, or reviewed evidence are `UNKNOWN`, not guessed.

## Capability Matching

For each model task, derive:

- task class and expected output;
- minimum reasoning, coding, vision, research, and context requirements;
- exact-text requirement;
- privacy and locality requirement;
- latency deadline;
- maximum cost/tokens;
- required evidence and verification method;
- prohibited models/task classes.

Filter ineligible profiles before scoring. A strong model with an unreachable connector is unavailable, not a fallback candidate.

## Quality-First Routing

Routing order:

1. satisfy safety, privacy, exactness, evidence, and capability constraints;
2. satisfy minimum quality and context requirements;
3. prefer profiles with verified strength for the task role;
4. prefer diversity only when it improves independent checking;
5. optimize latency and cost within the accepted quality set;
6. record why the selected model won and what alternatives were rejected.

Cheapest or fastest never overrides a required quality threshold.

## Cost And Token Budgeting

The plan defines soft and hard budgets by mission and task. The orchestrator estimates input, output, retries, Judge, and synthesis costs before invocation. Crossing a hard financial threshold requires approval. Token savings cannot remove required evidence or exact source text.

Budget evidence includes estimate method, profile pricing timestamp where available, actual token usage, actual cost if provider returns it, and variance.

## Context Budgeting

Allocate context by role:

- immutable instructions and contracts;
- exact task inputs;
- focused Flint retrieval;
- selected evidence references and necessary excerpts;
- prior task summaries with provenance;
- output schema and verification criteria;
- reserved response and tool budget.

Context truncation is explicit. Omitted material is listed or referenced. Summaries link to exact sources and cannot replace exact text where precision matters.

## Task Decomposition

Decompose when research, analysis, coding, vision, synthesis, and Judge roles have different requirements. Each subtask has ID, owner role, input contract, output schema, budget, dependencies, evidence, and verification.

Do not decompose to create activity. A single model call is preferred when it meets quality, context, evidence, and cost needs with lower coordination risk.

## Parallel Work

Parallel execution is permitted for independent source reviews, alternative analyses, bounded file inspections, or cross-checks. It is prohibited when tasks share mutable state, require sequential evidence, could duplicate side effects, or exceed budget.

Parallel branches preserve separate outputs and evidence. Synthesis does not erase disagreement.

## Synthesis

The synthesizer receives structured branch outputs, evidence references, conflicts, omissions, and success criteria. It does not receive hidden unbounded context by default. Synthesis separates fact, inference, recommendation, unknown, and conflict. Judge and Verification evaluate the synthesis against originals.

## Confidence

Confidence is attached to a decision or claim and derived from evidence coverage, agreement, model profile evidence, verification, and unresolved conflict. It is not the model's self-reported certainty. Missing proof lowers state to partial, unverifiable, or human review.

## Fallback Models

Fallback is allowed only when the alternative satisfies the same hard safety, privacy, exactness, context, and minimum-quality constraints. If no fallback qualifies, fail transparently.

Record:

- requested model;
- policy-selected model;
- actual model returned by provider;
- fallback used;
- failure that triggered fallback;
- why fallback remained eligible;
- quality or latency impact;
- verification outcome.

## Retry Behavior

Retry only classified transient provider, network, rate-limit, or malformed-response failures. Bound attempts, delay, token/cost budget, and total deadline. Do not retry deterministic invalid input, prohibited tasks, missing credentials, policy denial, or ambiguous side effects. Each attempt is evidence.

## Vision Routing

Use a vision-capable verified profile only when visual information is necessary. Preserve original image reference, dimensions, hash, crop/transform evidence, and task question. Image-based context compression is optional for layout-heavy material but cannot replace exact source assets or text verification.

## Exact-Text Routing

Code, contracts, prompts, manifests, commands, identifiers, financial values, legal language, schemas, diffs, and configuration require exact text. Provide source boundaries, encoding, path/version/hash, and truncation status. OCR, screenshots, summaries, or image compression are supporting context only.

## Memory Retrieval

Retrieve only relevant trusted Flint records with score, explanation, provenance, verification, conflicts, and scope. The orchestrator selects a bounded set based on task need. Untrusted memory may be inspected as evidence but is labeled and cannot silently guide authoritative action.

## Evidence Requirements

Every model step records prompt/input hashes or protected references, task role, profile snapshot, requested/selected/actual model, provider, token usage, latency, output reference, attempts, fallback, finish state, and verification. Sensitive prompts may be redacted while preserving audit hashes and approved secure references.

## Judge And Verification Boundaries

- Generator cannot verify itself merely by asserting correctness.
- Judge does not create missing runtime proof.
- Judge model selection follows a separate role profile and must be surfaced.
- Verification Contract evaluates expected versus actual result and evidence.
- Conflicting Judge/model outputs remain conflicts until resolved.
- A successful API response is not successful mission verification.

## Model Truth Inspectors

Inspectors always report requested, selected, and actual model; provider; fallback status and reason; task role; attempts; latency; tokens; cost when known; profile basis; and verification state. `NOT_RECORDED` and `NOT_APPLICABLE` remain valid truthful states.

## No Fake Capability Claims

- Profile registration does not mean runtime availability.
- Provider marketing does not prove Fusion capability.
- Unmeasured scores remain unknown.
- Model aliases do not prove the actual served model.
- Vision, long context, coding, research, privacy, and local status require evidence.
- A fallback may not be described as the requested model.
