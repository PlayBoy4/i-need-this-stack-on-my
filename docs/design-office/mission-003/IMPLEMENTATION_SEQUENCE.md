# FusionDesk Behavioral Contracts Implementation Sequence

Status: bounded plan only; no implementation authorized

## Sequencing Rules

- Preserve one canonical Executive path.
- Complete one bounded step, collect evidence, and obtain approval before expanding scope.
- Existing runtime owners are extended or projected; no duplicate runtime is created.
- Interface work follows the approved Hybrid C/A composition.
- Every step has an explicit rollback boundary.

## 1. Voice And Orchestration Interfaces

- **Scope:** Define provider-neutral capture, recognition, renderer, audio-route, and model-orchestration interfaces plus event/result schemas.
- **Dependencies:** Executive Command, model registry, RuntimeDispatcher, Verification Contract, Presence events.
- **Runtime contracts:** Voice Runtime and Model Orchestration contracts.
- **Acceptance criteria:** Interfaces carry stable IDs, truth fields, errors, fallback, evidence, privacy, and cancellation; no provider-specific types escape adapters.
- **Tests:** Schema validation, adapter contract fixtures, fallback truth, cancellation, redaction, exact-text classification.
- **Evidence required:** Contract snapshots, ownership map, test output, no duplicate path audit.
- **Non-goals:** Microphone access, VoxCPM2 installation, model provider changes, UI redesign.
- **Rollback boundary:** Remove unused interface modules and registry additions without changing existing execution.

## 2. Executive Home

- **Scope:** Specify and then implement the approved Mission Orbit structure with Executive Horizon field for idle, return, and selected-mission states.
- **Dependencies:** Executive View, approved mission-002 selection, component contracts, tokens.
- **Runtime contracts:** Executive Runtime, Presence, Flint Adaptation.
- **Acceptance criteria:** Command, recent verified result, ranked Flint context, mission edge, and Presence use real projections; no metric wall.
- **Tests:** Component contracts, empty/idle/return states, keyboard order, responsive and reduced-motion checks.
- **Evidence required:** BrowserRuntime captures at required viewports, AX tree, source projection IDs.
- **Non-goals:** Aggregate office implementation, voice capture, new runtime fields.
- **Rollback boundary:** Keep current Executive view available behind a reversible presentation flag until approval.

## 3. Canonical Command Path

- **Scope:** Reverify and consolidate all text, future voice, API, and automation entry behavior through Executive Command Contract and Mission Runtime.
- **Dependencies:** Executive Router, Planner, Command Center, mission APIs.
- **Runtime contracts:** Executive Runtime and Mission Lifecycle.
- **Acceptance criteria:** One command record and mission path; legacy or diagnostic bypasses labeled or removed; source preserved.
- **Tests:** Text/API fixtures, invalid input, approval classification, route and mission IDs, no direct tool dispatch.
- **Evidence required:** End-to-end event chain and persisted records.
- **Non-goals:** Changing tool implementations or adding voice provider.
- **Rollback boundary:** Route-level change isolated from runtime execution internals.

## 4. Active Mission Center

- **Scope:** Implement objective, active phase, office, interruption, evidence count, concise outcome, and active work object.
- **Dependencies:** Executive View, Mission Lifecycle, runtime step projections.
- **Runtime contracts:** Mission Lifecycle and Executive Runtime.
- **Acceptance criteria:** Every state derives from persisted truth; full timeline remains contextual; five concurrent missions do not duplicate center state.
- **Tests:** All lifecycle states, recovery, stale records, long content, zoom.
- **Evidence required:** State-source matrix and BrowserRuntime evidence.
- **Non-goals:** New mission states, fake progress, raw event feed.
- **Rollback boundary:** Component can fall back to existing mission projection without data migration.

## 5. Mission Edge

- **Scope:** Build narrow collapsible mission navigation with attention ordering and low-risk approval markers.
- **Dependencies:** Durable mission summaries and selected-mission state.
- **Runtime contracts:** Mission Lifecycle and Approval Contract.
- **Acceptance criteria:** Text state, no focus theft, background events do not auto-switch, tablet/phone sheet works.
- **Tests:** Sorting policy, five-plus missions, keyboard selection, collapse, screen-reader labels.
- **Evidence required:** Mission IDs, state fixtures, viewport and AX captures.
- **Non-goals:** Project management, kanban, percentage progress.
- **Rollback boundary:** Mission edge isolated from mission persistence and selection API.

## 6. Presence States

- **Scope:** Render approved peripheral Presence from real events in desktop, tablet, phone, and reduced motion.
- **Dependencies:** Presence Engine and mission selection.
- **Runtime contracts:** Presence Contract.
- **Acceptance criteria:** Text/evidence mapping for every state; silence policy; no continuous decorative motion.
- **Tests:** Event mapping, duplicate announcement suppression, degraded/offline, background mission behavior.
- **Evidence required:** Event IDs, AX announcements, reduced-motion capture.
- **Non-goals:** Voice synthesis, agent character, simulated state.
- **Rollback boundary:** Existing Presence projection remains authoritative and renderer can revert independently.

## 7. Approval Experience

- **Scope:** Implement low-risk mission approval and high-risk global interruption using durable checkpoints.
- **Dependencies:** Mission Lifecycle approval methods, risk policy, authenticated identity plan.
- **Runtime contracts:** Approval and Mission Lifecycle contracts.
- **Acceptance criteria:** Exact action, risk, evidence, consequence, expiry, approve/reject, and audit record; no rerun of verified steps.
- **Tests:** Grant, reject, stale, timeout policy, recovery, high/low presentation, voice ambiguity fixture.
- **Evidence required:** Approval record, state transition, focus behavior, rejection proof.
- **Non-goals:** Inferring approval from model text or UI timer scheduling.
- **Rollback boundary:** Approval UI can revert while durable gate remains unchanged.

## 8. Verified Result

- **Scope:** Build result object with verification, recommendation, evidence, next action, uncertainty, and failure variants.
- **Dependencies:** Verification Contract, Judge, Executive Response.
- **Runtime contracts:** Executive Runtime and Mission Lifecycle.
- **Acceptance criteria:** Unverified output cannot look complete; model truth and evidence links resolve.
- **Tests:** Verified, partial, failed, unverifiable, review-required, no-evidence, model-fallback cases.
- **Evidence required:** Verification fixtures and claim-to-evidence links.
- **Non-goals:** New Judge logic or decorative success animation.
- **Rollback boundary:** Result renderer can fall back to current verified response without record changes.

## 9. Flint Inspector

- **Scope:** Ranked memories, provenance, related missions, decisions, conflicts, and relationship inspector.
- **Dependencies:** Flint Retrieval records and privacy policy.
- **Runtime contracts:** Flint Adaptation Contract.
- **Acceptance criteria:** Score/explanation visible; conflicts preserve originals; untrusted model text excluded by default; list is canonical.
- **Tests:** Ranking, provenance, conflict, correction, broken links, privacy filters, keyboard flow.
- **Evidence required:** Real/fixture record IDs, retrieval explanations, AX and viewport captures.
- **Non-goals:** Freeform graph, external note app, trust decisions in UI.
- **Rollback boundary:** Inspector is read-only and removable without modifying Flint records.

## 10. Model-Truth Inspector

- **Scope:** Surface requested, selected, actual model, role, provider, attempts, fallback, tokens, cost, latency, and verification.
- **Dependencies:** Model execution proof and profile snapshot.
- **Runtime contracts:** Model Orchestration and Verification contracts.
- **Acceptance criteria:** `NOT_RECORDED` and `NOT_APPLICABLE` truthful states; fallback never hidden.
- **Tests:** Direct, fallback, failed, alias mismatch, missing proof, no-model mission.
- **Evidence required:** Execution attempts and verification references.
- **Non-goals:** Model picker on primary command surface.
- **Rollback boundary:** Inspector reads optional fields and does not block existing missions except where verification already requires truth.

## 11. Token And Routing Telemetry

- **Scope:** Record estimated/actual tokens, budget, latency, cost where known, context allocation, routing reason, and retries.
- **Dependencies:** Provider usage data, Orchestration profile schema, redaction policy.
- **Runtime contracts:** Model Orchestration Contract.
- **Acceptance criteria:** Unknown values remain unknown; telemetry is diagnostic and linked to step/model truth.
- **Tests:** Budget variance, missing provider usage, redaction, parallel branch totals, retry costs.
- **Evidence required:** Provider responses or explicit estimate method and timestamps.
- **Non-goals:** Permanent metric wall or cost-only routing.
- **Rollback boundary:** Additive telemetry fields can be ignored by existing readers.

## 12. Bounded VoxCPM2 Integration

- **Scope:** Implement one `VoiceRenderer` adapter for verified text-to-audio behind the provider-neutral interface.
- **Dependencies:** Approved license/runtime, local or remote environment, voice profile, audio routing, privacy review.
- **Runtime contracts:** Voice Runtime Contract.
- **Acceptance criteria:** Distinctly Fusion non-imitative voice; renderer truth, cancellation, captions, fallback, and latency evidence.
- **Tests:** Synthesis, stop, malformed text, long text segmentation, route loss, fallback, privacy/redaction.
- **Evidence required:** Renderer/version, input hash, output reference, latency, actual route, listening review approval.
- **Non-goals:** Wake word, ASR, real-person imitation, always-on microphone.
- **Rollback boundary:** Disable adapter and return to captions/text without changing Executive behavior.

## 13. BrowserRuntime And Verification Overlays

- **Scope:** Connect browser evidence, screenshot/DOM/AX proof, and verification state to active work and inspectors.
- **Dependencies:** BrowserRuntime, evidence store, Verification Contract.
- **Runtime contracts:** Executive Runtime and Verification Contract.
- **Acceptance criteria:** Visual claims link to exact evidence; screenshots never replace exact code/contracts; no fake browser-active state.
- **Tests:** URL/DOM/screenshot proof, stale evidence, failed navigation, reduced-motion, inspector focus.
- **Evidence required:** Browser session, source URL, hashes, screenshot/AX references, verification result.
- **Non-goals:** New browser engine or decorative live preview.
- **Rollback boundary:** Overlays are read-only projections over preserved evidence.

## 14. Accessibility And Mobile Validation

- **Scope:** Validate complete primary workflow on keyboard, screen reader, touch, phone, tablet, zoom, captions, and reduced motion.
- **Dependencies:** Bounded workflow implementation and AccessibilityVerifier.
- **Runtime contracts:** Presence, Voice, Approval, and Mission Lifecycle contracts.
- **Acceptance criteria:** One command form; deterministic order; 44px targets; no overflow; truthful announcements; mobile is structurally designed.
- **Tests:** Automated checks plus human keyboard, screen-reader, voice-caption, and mobile walkthroughs.
- **Evidence required:** AX results, captures, focus sequence, contrast, target sizes, zoom and motion reports.
- **Non-goals:** Baseline approval or unrelated interface redesign.
- **Rollback boundary:** Revert bounded workflow presentation while preserving runtime changes already independently verified.

## 15. Visual Evidence And Baseline Review

- **Scope:** Capture required BrowserRuntime evidence, compare approved baselines, run deterministic Design Quality and advisory Fable review.
- **Dependencies:** All prior bounded workflow gates pass.
- **Runtime contracts:** Visual Evidence Review and Design Workflow.
- **Acceptance criteria:** Desktop, laptop, tablet, phone, 200 percent zoom, and reduced motion evidence; no unexplained diffs or deterministic failures.
- **Tests:** Visual baseline comparison, token, component, accessibility, overflow, clipping, and state-truth checks.
- **Evidence required:** Screenshot paths/hashes, diffs, QA outputs, advisory critique, human approval record.
- **Non-goals:** Updating baselines to hide failure or implementing another workflow.
- **Rollback boundary:** Do not approve new baselines; revert the bounded visual slice if human review rejects it.

## Required Gate Between Steps

Each step ends with files changed, tests, evidence, blockers, model truth where applicable, and git status. No next step begins from documentation alone or without the required human selection and deterministic proof.
