# FusionDesk Executive Unlock Plan

Audit date: 2026-07-16
Source of truth: `docs/FUSION_CAPABILITY_MATRIX.md`

## Objective

Unlock FusionDesk as a coherent Executive assistant without adding duplicate systems or importing repositories. Every phase must preserve:

`Command Center -> Executive -> Reality Context -> Mission Runtime -> Capability Resolver -> Mission Lifecycle -> Seat Assignment -> RuntimeDispatcher -> Verification Contract -> Tool/Model Runtime -> Judge -> Flint Retrieval -> Verified Result`

Each item below states the capability Fusion gains. External systems may be studied later, but implementation must remain native to FusionDesk's contracts.

## Design-Ready Checkpoint Truth

- Executive Planner: **IMPLEMENTED**
- Mission Requirements: **COMPLETE**
- Runtime truth enforcement: **COMPLETE**
- Durable capability proofs: **IMPLEMENTED**
- Design tokens: **IMPLEMENTED**
- Component contracts: **IMPLEMENTED**
- SSE concurrency: **VERIFIED**
- Accessibility automation: **VERIFIED**
- Visual baselines: **VERIFIED**
- Design-quality rubric: **IMPLEMENTED**
- Baseline blockers: **CLEARED**
- Major redesign readiness: **READY_FOR_MAJOR_UI_REDESIGN**

## Implementation Status

| Executive Core Capability | Status | Evidence |
| --- | --- | --- |
| Capability Resolver | COMPLETE | Registry-driven selection, truthful unavailable states, runtime binding, and resolver events are implemented and tested. |
| Verification Contract | COMPLETE | Runtime evidence contracts, model truth, Flint verification, and evidence-gated completion are implemented and tested. |
| Mission Lifecycle | IMPLEMENTED_WITH_REMAINING_HARDENING | Durable state, atomic persistence, checkpoint resume, approval decisions, cancellation, and restart recovery are implemented; live multi-process soak testing remains. |
| Flint Semantic Retrieval | COMPLETE_WITH_GOVERNANCE_REMAINING | Trusted semantic records, deterministic ranking, score explanations, provenance, immutable conflict records, verified mission indexing, and bounded pre-planning recall are implemented and tested; privacy, retention, and stale-memory governance remain. |
| Internet Intelligence | COMPLETE_WITH_PROVIDER_DEPENDENCY | OpenRouter public search, safe HTTPS retrieval, provenance, freshness, evidence synthesis, Verification Contract, Judge handoff, and trusted Flint indexing completed a live Command Center mission; continued public search depends on OpenRouter availability, credentials, and account budget. |
| Browser Control | COMPLETE_WITH_PROCESS_LOCAL_SESSIONS | Chrome CDP actions, approval policy, evidence verification, and local/public proofs are complete; browser sessions and ownership remain process-local and are not replayed after restart. |
| Bounded Coding and Test Runtime | COMPLETE_WITH_HOST_ISOLATION_REMAINING | Post-restart mission `create-an-isolated-coding-proof-work-6befc16a` completed inspect/fail/patch/pass/diff/Judge/Flint/rollback/close with final `VERIFIED` status. Host-level CPU, memory, process, and network isolation remains a separate capability. |
| Mission Requirements Enforcement | COMPLETE | Commands, plans, and missions persist mandatory capability/evidence contracts; compilation and completion gates prevent model/Judge substitution. |
| Durable Capability Proof Projection | COMPLETE_WITH_PROVIDER_HEALTH_DEPENDENCY | Connector-qualified local proofs rehydrate after restart; provider-backed proofs become `STALE_PROOF` until current health is observed. |
| Pre-Redesign Runtime Truth | READY_FOR_MAJOR_UI_REDESIGN | Runtime truth remains valid. One Executive command path, zero required token warnings, real SSE concurrency, three complete BrowserRuntime accessibility audits, ten matching approved baselines, and a passing deterministic design review authorize redesign through the existing frontend. |

## Design Baseline Gate

**Capability gained:** Fusion can evaluate future interface changes against deterministic design, accessibility, event-truth, and screenshot evidence without adding a frontend framework or a second QA path.

- COMPLETE: machine-readable tokens cover color, semantic state, surface, text, spacing, radii, borders, elevation, glow, layout, typography, motion, reduced motion, breakpoints, touch, focus, and contrast.
- COMPLETE: 13 native component contracts define required data, states, accessibility, keyboard behavior, responsive behavior, evidence, and forbidden fake states.
- COMPLETE: SSE uses persisted Executive View events, stable IDs, independent clients, `Last-Event-ID`, bounded heartbeat metadata, and no second event queue.
- COMPLETE: Verification Contract and Presence Engine recognize the design evidence and event contracts.
- COMPLETE: the hidden legacy `chatForm`, prompt, chat listeners, session bootstrap, and dead mission-form listener are removed; one Executive command form remains.
- COMPLETE: visible labels, bounded polite/assertive announcements, persistent mission state, 44px controls, explicit reduced motion, focus, and status text pass.
- COMPLETE: required token warnings are zero; exemptions are empty and generated CSS matches the JSON source.
- COMPLETE: ten approved desktop/mobile/zoom/reduced-motion fixture baselines are stored and exact pixel comparison reports `MATCH` with no layout issues.
- COMPLETE: three live BrowserRuntime accessibility audits pass 14/14 checks with zero `FAILED`, `WARNING`, or `NOT_TESTED`.
- COMPLETE: baseline approval history preserves prior and approved hashes, changed regions, reasons, and QA modes.

Readiness decision: **READY_FOR_MAJOR_UI_REDESIGN**.

Major redesign may now begin through the current vanilla frontend and canonical Executive APIs. Every redesign increment must rerun token generation, focused design tests, full tests, registry validation, and the ordinary non-updating baseline command before any explicit visual approval.

## Delivery Gates

No capability is promoted to LIVE until all of these are true:

1. One architectural owner and one normal execution path are documented.
2. The RuntimeDispatcher or connector adapter performs a real action.
3. Inputs, outputs, timeouts, retries, approval requirements, and failure shapes are explicit.
4. Proof identifies what actually happened.
5. Requested, selected, and actual models plus fallback status/reason are recorded when a model participates.
6. Unit, contract, failure, and end-to-end tests pass.
7. Flint stores the verified result and can recall it.
8. The UI reports only emitted runtime events.

## PHASE 1 — Executive Core

Required for Fusion to operate independently.

### 1. Canonical Capability Resolver — COMPLETE

**Capability gained:** Fusion can convert any selected skill into a validated workflow of runtime contracts instead of relying on phrase-specific branches.

- Define a native capability contract: capability ID, adapter, input schema, output schema, proof schema, timeout, risk, and approval policy.
- Compile skill `required_tools` and connector requirements into those contracts.
- Reject unresolved requirements before model execution.
- Keep `_build_runtime_steps()` only as a migration layer until every live capability has one resolver-owned path.

Acceptance gate:

- A registered skill with a live adapter compiles and executes.
- A skill with a missing adapter returns a structured blocker.
- A registry entry can never become live through credentials or UI labels alone.

### 2. Durable Mission State Machine — IMPLEMENTED_WITH_REMAINING_HARDENING

**Capability gained:** Fusion can run long missions, survive refresh/restart, retry bounded failures, and report exact state.

- Persist each state transition before and after runtime invocation.
- Add queued, running, waiting-for-approval, retrying, completed, failed, and cancelled states.
- Resume only idempotent or explicitly recoverable steps.
- Separate the backend service lifecycle from browser sessions.

Acceptance gate:

- Restart the backend during a mission and recover without duplicate side effects.
- Refreshing phone or desktop UI does not lose mission state.
- A failed step identifies exact stage, runtime, attempt, and blocker.

### 3. Approval Resume

**Capability gained:** Fusion can safely continue protected actions after an explicit human decision.

- Persist approval requests with action summary, risk, exact inputs, expiration, and mission step.
- Add approve, reject, and cancel transitions.
- Revalidate context and credentials immediately before approved execution.
- Never interpret a model response as approval.

Acceptance gate:

- Protected action stops before side effects.
- Wrong user/session cannot approve.
- Approved mission resumes exactly once from the stopped step.

### 4. Verification Contracts — COMPLETE

**Capability gained:** Fusion can distinguish a plausible answer from a proven deliverable.

- Replace `verify_task()` non-empty-output checks with capability-specific validators.
- Require artifact existence/hash for files, exit status for commands, source records for research, schema checks for structured output, and assertion results for code.
- Judge receives proof and validator results, not only draft text.
- Unsupported claims cause `needs_review`, not completion.

Acceptance gate:

- A fluent but unsupported model answer fails verification.
- A missing or altered artifact fails verification.
- Judge cannot promote failed validator evidence to success.

### 5. Universal Model Truth

**Capability gained:** Fusion can always explain model selection and failover without ambiguity.

Every model-bearing result must include:

- `requested_model`
- `selected_model`
- `actual_model_used`
- `fallback_used`
- `fallback_reason`
- provider, latency, token usage, and bounded cost estimate

Acceptance gate:

- Draft, specialist, and Judge calls each expose normalized truth.
- Soft refusal and provider failure record distinct fallback reasons.
- Inactive aliases never reach a provider call.

### 6. Flint Semantic Retrieval — COMPLETE_WITH_GOVERNANCE_REMAINING

**Capability gained:** Fusion can recall relevant verified knowledge instead of only saving files.

- Define project, mission, decision, person, lesson, and contradiction records.
- Add local relevance search with provenance and recency.
- Retrieve only bounded, relevant context before planning.
- Preserve source links and distinguish recalled fact from inference.

Acceptance gate:

- A later mission retrieves a relevant earlier decision and cites its memory path.
- Contradictory records are surfaced, not silently merged.
- Sensitive memory obeys explicit scope and retention rules.

Core ranking, provenance, trust gating, conflict preservation, RuntimeDispatcher verification, and pre-planning recall are complete. Policy enforcement for privacy, retention, stale records, and cross-scope authorization remains a separate governance gate.

## PHASE 2 — Research Office

Capability acquisition and knowledge gathering.

### 1. Internet Intelligence — COMPLETE_WITH_PROVIDER_DEPENDENCY

**Capability gained:** Fusion can search and read current public sources with citations and freshness.

- COMPLETE: source-neutral typed search and read contracts.
- COMPLETE: normalized URL, title, publication time, retrieval time, excerpt, source type, content hash, freshness, and trust tier.
- COMPLETE: original source evidence is preserved before and after synthesis; verified records enter Flint without mutation.
- COMPLETE: HTTPS-only retrieval, domain controls, private-address blocking, redirects, timeouts, byte limits, content allowlists, read-only user agent, and deduplication.
- COMPLETE: OpenRouter's current `openrouter:web_search` server tool provides bounded Exa discovery through `OPENROUTER_API_KEY`; snippets remain discovery metadata and cannot support FACT.
- COMPLETE: provider states and events distinguish missing configuration/credential, authentication failure, rate limiting, provider error, blocked egress, disabled state, and verified LIVE state.
- COMPLETE: final-code mission `research-the-design-md-capability-co-4fa37c90` discovered five citations, safely retrieved all five sources, passed Verification Contract and Judge, and indexed a trusted Flint record.
- REMAINING HARDENING: persist provider health across restarts, add account-level budget policy, pin validated DNS addresses through connection, and enrich source-author metadata.

### 2. GitHub Read Intelligence

**Capability gained:** Fusion can inspect remote repositories, code, issues, and pull requests through the same evidence model.

- Start read-only.
- Keep local Git inspection and remote GitHub access as distinct capabilities.
- Require commit SHA or branch/ref in every repository claim.

### 3. Browser Control and Verification — COMPLETE_WITH_PROCESS_LOCAL_SESSIONS

Status: **COMPLETE_WITH_PROCESS_LOCAL_SESSIONS**. Chrome CDP runtime, action contracts, safety policy, lifecycle evidence, and deterministic fixture are implemented. Local Command Center mission `open-the-approved-local-fusiondesk-b-7e223220` verified every registered action. Public read-only mission `run-a-public-browser-read-only-proof-93b7ff63` verified outbound HTTPS inspection and screenshot capture without interaction. Sessions are not durable across dashboard process restarts.

**Capability gained:** Fusion can inspect and interact with web interfaces while returning visual and DOM evidence.

- Add inspect, click, type, screenshot, and verify contracts.
- Restrict credentials, uploads, purchases, publishing, and destructive actions behind approval.
- Record page URL, action, resulting state, screenshot path, and failure evidence.

### 4. Research Synthesis

**Capability gained:** Fusion can produce source-backed recommendations rather than model-only summaries.

- Separate facts, inferences, unknowns, and recommendations.
- Require competing-source comparison for consequential claims.
- Feed source evidence to Judge and Flint.

Phase gate:

- One Executive mission searches, reads, cites, synthesizes, judges, saves, recalls, and returns evidence through the canonical path.

## PHASE 3 — Engineering Office

Code creation and verification.

### 1. Bounded Coding Runtime — COMPLETE_WITH_HOST_ISOLATION_REMAINING

**Capability gained:** Fusion can inspect, patch, and verify code rather than only generate text or replace files.

- COMPLETE: repository scope, allowed/denied paths, bounded patch format, before/after hashes, diff evidence, rollback, and workspace closure.
- COMPLETE: canonical Capability Resolver, Mission Runtime, RuntimeDispatcher, Verification Contract, Judge, and Flint integration without a duplicate execution path.
- COMPLETE: sensitive paths, `.env`, `.git`, secrets, and `phone/claude-screen-to-phone` are denied; commit and push are unavailable.
- COMPLETE: post-restart Command Center mission `create-an-isolated-coding-proof-work-6befc16a` completed the full bounded proof with Fable Judge and Flint evidence.
- REMAINING: optional coding-model generation must stay under Seat Assignment and Model Router control if acquired later.

### 2. Test Runtime — COMPLETE_WITH_HOST_ISOLATION_REMAINING

**Capability gained:** Fusion can execute the relevant test suite and persist objective validation.

- COMPLETE: `test.run` has allowlisted focused pytest/unittest commands, timeout, output bounds, exit-code evidence, bytecode suppression, and Verification Contract status.
- COMPLETE: targeted tests are distinct from canonical full-suite validation; both are recorded explicitly.
- COMPLETE: required tests cannot be omitted while claiming verified completion.
- REMAINING: host-level CPU, memory, process, and network isolation belongs to the isolated-execution capability below.

### 3. Isolated Execution

**Capability gained:** Fusion can run generated or untrusted code without granting unrestricted host access.

- Enforce CPU, memory, wall-time, network, process, and filesystem boundaries.
- Mount only approved workspace paths.
- Preserve logs and exit evidence without exposing secrets.

### 4. Repository Intelligence

**Capability gained:** Fusion can map ownership, dependencies, execution paths, tests, and change impact before editing.

- Build a native codebase map from local and remote repository evidence.
- Link symbols to tests and runtime owners.
- Use the map during planning and Judge review.

### 5. Artifact-Specific Processing

**Capability gained:** Fusion can safely process documents and data with typed verification.

- Add PDF, DOCX, spreadsheet, and image-text ingestion contracts.
- Add dataset schema, calculation, and chart proof for data analysis.
- Validate generated artifacts by reopening and inspecting them.

Phase gate:

- One Executive mission inspects a repository, patches code, runs targeted and full tests, judges evidence, saves memory, and returns a verified diff without bypassing Executive.
- CURRENT: the post-restart Command Center proof reached expected failing test, patch, passing test, Judge, Flint save, physical rollback, restored-file inspection, workspace close, and final `VERIFIED` completion. Host-level isolation remains a separate production hardening gate.

## PHASE 4 — Voice Interface

Wake phrase, speech, response.

### 1. Voice State Contract

**Capability gained:** Fusion can represent wake, listening, transcription, confirmation, execution, interruption, approval, speaking, and idle as real events.

- Keep Presence Engine as renderer-neutral state owner.
- Do not display listening or speaking without an observed voice event.

### 2. Speech Input

**Capability gained:** Fusion can accept a spoken Executive command from desktop or phone.

- Bind transcription to an authenticated session.
- Show and optionally confirm sensitive or ambiguous intent before execution.
- Preserve typed fallback.

### 3. Spoken Verified Response

**Capability gained:** Fusion can speak the verified result, warning, or approval request.

- Speak only the final verified response, never hidden reasoning or unverified drafts.
- Support interruption and resume from a known state.

### 4. Secure Phone Channel

**Capability gained:** Fusion can receive authenticated phone commands reliably.

- Complete Telegram allowed-chat configuration and authorization tests.
- Preserve the existing `phone/claude-screen-to-phone` exclusion.
- Route phone commands through the same Executive endpoint as desktop.

Phase gate:

- A spoken phone mission reaches Executive, emits real Presence events, requests approval when required, returns a spoken verified result, and survives client reconnect.

## PHASE 5 — Advanced Systems

Prediction, trading, media, and autonomous workflows.

### 1. TradeMaster Market Evidence

**Capability gained:** TradeMaster can ground analysis in timestamped market data instead of model knowledge alone.

- Add snapshot, candles, news, and ticker-detail contracts.
- Enforce freshness and market-session timestamps.
- Keep all trading output decision-support only; trade execution requires explicit approval and a separate capability.

### 2. Media Compute

**Capability gained:** Fusion can launch bounded media jobs, monitor cost/state, recover, stop, and verify downloaded artifacts.

- Add template, start, status, stop, and artifact contracts.
- Estimate cost before approval.
- Verify media files after download.

### 3. Social Operations

**Capability gained:** Fusion can schedule approved content and collect analytics through platform-specific adapters.

- Implement one platform capability at a time.
- Require account scope, idempotency, content preview, and explicit publish approval.
- Feed verified analytics back into Flint.

### 4. Autonomous Workflow Policy

**Capability gained:** Fusion can repeat approved low-risk work while remaining bounded and auditable.

- Define budgets, schedules, stopping conditions, escalation thresholds, and review windows.
- Prohibit autonomous financial actions, credential changes, publishing, and paid resource creation without explicit policy and approval.

Phase gate:

- A scheduled mission executes only pre-approved low-risk steps, stops at every protected boundary, records cost/evidence, and produces a reviewable Flint history.

## Recommended Implementation Order

1. Capability resolver and adapter contract.
2. Verification contracts and universal model truth.
3. Durable mission state plus approval resume.
4. Flint long-term retrieval.
5. Bounded coding and `test.run` adapters.
6. Internet intelligence and source evidence.
7. Browser inspection/control/verification.
8. Isolated execution runtime.
9. Secure phone/voice lifecycle.
10. TradeMaster market data, media compute, and social operations.

## Required Test Program

### Executive Core

- Canonical path test proving every user surface reaches Executive exactly once.
- Capability resolver contract tests for live, missing-adapter, missing-credential, and approval states.
- Restart/recovery, cancellation, retry, idempotency, and duplicate-side-effect tests.
- Approval authorization, rejection, expiry, and resume tests.
- Negative verification tests using plausible but unsupported model output.
- Universal model-truth tests for requested, selected, actual, hard fallback, soft fallback, and no fallback.
- Flint relevance, provenance, contradiction, privacy, and stale-memory tests.

### Research Office

- Search/read adapter contract tests with source timestamps and citations.
- Rate-limit, timeout, malformed source, blocked page, and stale-data tests.
- Browser action proof and approval-boundary tests.

### Engineering Office

- Patch conflict, path escape, rollback, timeout, and secret-redaction tests.
- Targeted versus full-suite test-state tests.
- Sandbox network/filesystem/process isolation tests.
- End-to-end code change with artifact, diff, test, Judge, and memory proof.

### Voice and Advanced Systems

- Authenticated phone session, reconnect, interruption, and spoken-response tests.
- Market freshness and financial-approval tests.
- GPU budget, cancellation, artifact-integrity, and cleanup tests.
- Social idempotency, account-scope, approval, and analytics ingestion tests.

## Exit Criteria for a Complete Executive Assistant

FusionDesk is ready for real Executive use when a user can state a multi-step outcome once and Fusion can:

1. Ground itself in current reality.
2. Resolve every required capability before execution.
3. Ask for missing configuration or approval without pretending progress.
4. Execute through bounded, replaceable runtimes.
5. Recover from provider and process failures.
6. Verify artifacts and claims against proof.
7. Report complete model truth.
8. Save and later retrieve relevant verified memory.
9. Survive frontend refresh and backend restart.
10. Return a verified result with evidence, tests, blockers, and git status.
