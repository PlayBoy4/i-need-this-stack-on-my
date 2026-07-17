# FusionDesk Flint Adaptation Contract

Status: behavioral memory and adaptation contract

## Purpose

Define how verified mission experience improves future planning while Flint remains the canonical memory system and historical truth remains immutable.

Flint adaptation means retrieving relevant verified experience and creating new versioned conclusions. It does not mean silently changing old records, training on all conversation, or allowing model prose to become trusted memory.

## What Flint Stores

When policy, evidence, and verification allow, Flint stores:

- verified mission outcomes;
- executive decisions and approval records;
- source and runtime evidence references;
- strategies and their observed outcomes;
- failures, recovery decisions, and validation lessons;
- scoped operating preferences explicitly stated or repeatedly verified;
- provenance, verification state, trust reason, and evidence hash;
- conflicts and contradictions that preserve both originals;
- relationships among commands, missions, plans, artifacts, evidence, decisions, people, projects, and capabilities;
- supersession, decay, correction, and forgetting records.

## What Flint Does Not Store As Trusted Semantic Memory

- unverified model output;
- raw chain-of-thought or hidden reasoning;
- secrets, credentials, tokens, or unnecessary sensitive data;
- raw audio or voice biometrics by default;
- every conversation turn without a durable purpose;
- transient UI state, animation state, or Presence styling;
- speculative capability claims;
- merged conflict summaries that destroy originals;
- inferred global preferences from one action;
- stale health observations presented as current fact.

Excluded material may remain in approved operational logs or mission evidence according to separate retention policy, but it is not trusted retrieval context.

## Canonical Record Requirements

Every semantic record includes:

- immutable record ID and type;
- created and updated timestamps;
- content, subject, predicate, and value where applicable;
- scope, tags, source kind, and source path;
- verification state, trusted state, and trust reason;
- original evidence references and evidence hash;
- related mission, decision, capability, or artifact IDs;
- privacy and retention class;
- conflicts, supersession, decay, or correction links.

## Decisions

Decision records preserve question, alternatives, recommendation, Gerald's decision, rationale if supplied, evidence, approval scope, effective date, and later outcome. A later decision links through supersession; it does not overwrite the earlier choice.

## Evidence

Evidence remains owned by its original runtime or verified record. Flint stores references, hashes, provenance, and the claim relationship. Broken references remain visible as broken and do not disappear from history.

## Outcomes

Outcomes distinguish expected result, actual result, verification state, side effects, user acceptance/correction, and follow-up. Completion without accepted verification is not a trusted successful outcome.

## Strategies

A strategy is eligible for trusted reuse only when linked to verified outcomes and scoped to the conditions under which it worked. Strategy confidence reflects evidence quantity, recency, consistency, and conflicts. Strategy retrieval never grants execution authority.

## Failures

Failure records preserve phase, capability, runtime, inputs summary, failure class, evidence, retry/recovery result, and safe next action. Repeated failures may support a versioned routing warning or policy, but originals remain unchanged.

## Preferences

Preferences require explicit Gerald instruction or repeated verified behavior with transparent confirmation. They include scope, source, confidence, effective time, and revocation path. Consequential approval preferences cannot be inferred to bypass the Approval Contract.

## Provenance

Every retrieved claim can answer:

- where it came from;
- which mission or source produced it;
- who decided or corrected it;
- how it was verified;
- which evidence supports it;
- whether it conflicts or has been superseded;
- when it was last confirmed.

## Conflicts

Conflicting records remain immutable. Flint creates a separate conflict record linking all originals, predicates, values, evidence, and detection time. Retrieval surfaces the conflict and does not silently choose a winner. Resolution creates a new decision or correction record.

## Decay And Supersession

Decay reduces routing weight when knowledge is time-sensitive, repeatedly contradicted, or outside its valid conditions. Decay never deletes evidence or changes historical trust state. Supersession links a newer verified record to the older record and explains why the new record should guide current decisions.

Time-sensitive facts require a `valid_at`, `expires_at`, or revalidation policy. Recency alone does not imply relevance or truth.

## Retrieval Relevance

Every result includes relevance score and explanation, matched terms or relationship basis, trust state, verification, provenance, conflicts, and scope. Retrieval prioritizes mission need and filters by privacy. Unrelated memories must rank below relevant records. A relationship or semantic rank cannot override an explicit conflict or trust restriction.

## Adaptation After Mission Completion

After a mission reaches accepted verification:

1. index the verified outcome and evidence;
2. record Gerald's approval, rejection, correction, or acceptance;
3. compare expected and actual results;
4. identify reusable lesson, preference, strategy, failure, or routing evidence;
5. create new scoped records with links to source mission;
6. detect conflicts with existing records;
7. leave originals intact;
8. make new records eligible for focused retrieval only according to trust and privacy policy.

Adaptation failure does not change the mission's verified execution result; it records that future learning was not completed.

## Executive Correction

Gerald can correct a result, preference, strategy, or interpretation. Correction creates a new record linked to the corrected record and supporting evidence. The original remains visible, receives correction/supersession metadata, and is down-ranked for current guidance according to policy.

## Forgetting

Forgetting is explicit, scoped, auditable, and privacy-aware. Modes may include:

- exclude from retrieval while preserving required audit evidence;
- redact a sensitive field with a tombstone and authority record;
- expire transient preference;
- delete where legally and operationally permitted;
- retain an irreversible-delete audit without retaining deleted content.

Models, UI components, and background adaptation cannot forget records autonomously.

## Privacy

- Apply data minimization before write.
- Record privacy class and authorized scope.
- Separate personal, project, business, financial, medical, legal, and credential-sensitive material.
- Do not send private records to remote models without compatible policy and authorization.
- Retrieval filters privacy before ranking.
- Voice audio, secrets, and raw sensitive payloads are excluded by default.

## Auditability

Every write, retrieval, conflict, correction, supersession, decay, and forgetting operation produces an auditable event with actor, reason, source IDs, timestamp, policy, result, and evidence. The UI may summarize but cannot conceal original state.

## Planning Improvement Contract

Future planning uses a bounded retrieval package:

- relevant trusted outcomes and decisions;
- applicable strategies and preferences;
- unresolved conflicts and known failures;
- relevance explanations and provenance;
- exact evidence references when precision matters.

The Planner records which memories influenced its decision. If no relevant trusted memory exists, it says so. Retrieved memory advises planning but cannot override current Reality Context, capability truth, approval policy, or verification.

## Invariants

- Original evidence remains intact.
- Unverified model text is never trusted semantic memory.
- Conflicts are preserved, not averaged away.
- Every result explains relevance.
- Historical truth is not silently rewritten.
- Adaptation changes future context through new records only.
