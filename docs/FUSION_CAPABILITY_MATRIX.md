# FusionDesk Executive Capability Matrix

Audit date: 2026-07-15
Workspace: `/Users/landlord/Documents/Codex/2026-06-24/i-need-this-stack-on-my`
Scope: capability audit updated after the bounded coding and test runtime implementation and Command Center proof attempts.

## Audit Standard

FusionDesk is evaluated against the canonical execution path:

`Command Center -> Executive -> Reality Context -> Mission Runtime -> Capability Resolver -> Mission Lifecycle -> Seat Assignment -> RuntimeDispatcher -> Verification Contract -> Tool/Model Runtime -> Judge -> Flint Retrieval -> Verified Result`

A registry entry is not an executable capability. A capability is **LIVE** only when the current code has a reachable adapter, bounded failure handling, proof output, and test or live-runtime evidence.

### State Definitions

| State | Meaning |
| --- | --- |
| LIVE | A real, reachable runtime path exists and current evidence verifies it. |
| PARTIAL | Some useful execution exists, but the capability is incomplete or not reachable through the full canonical path. |
| REGISTERED ONLY | A registry/profile/skill definition exists without current execution proof. |
| MISSING ADAPTER | The capability is named but no RuntimeDispatcher or connector implementation invokes it. |
| MISSING CONFIGURATION | Code exists, but required non-secret configuration or a runtime target is absent. |
| MISSING CREDENTIAL | Code or registry requires a credential that is not configured. This does not imply an adapter exists. |
| BLOCKED BY APPROVAL | Fusion correctly stops a sensitive action, but the action cannot proceed until a human approves it. |
| UNKNOWN | Current evidence cannot prove availability or failure. |

## Evidence Snapshot

- `GET /api/system/health` returned `ok: true` from the persistent dashboard process on port 4899 after restart.
- The current capability report contains 80 low-level capabilities: 18 live/reachable, 1 wired but missing configuration, 37 registered but not wired, and 24 social placeholders.
- Live mission `research-the-design-md-capability-co-4fa37c90` used `openai/gpt-4o-mini` for search discovery, `anthropic/claude-sonnet-5` for synthesis, and `anthropic/claude-fable-5` for Judge arbitration; none used fallback.
- OpenRouter web search returned five citations. All five URLs were safely retrieved and hashed; no source was rejected in the final-code proof.
- Internet Intelligence adapter tests passed with `26 passed` during its delivery.
- Registry validation passed: 68 skills, 14 connectors, 11 model profiles.
- Bounded Coding Runtime tests pass with `24 passed`; the current full suite passes with `256 passed`.
- Registry validation now passes with 68 skills, 15 connectors, and 11 model profiles.
- Command Center mission `create-an-isolated-coding-proof-work-4cc49b99` proved a real failing test, deterministic patch, passing test, bounded Fable Judge call, Flint evidence save, and byte-for-byte rollback. Its rollback verifier rejected an unrelated untracked evidence directory; that directory is now ignored, but a final post-fix mission could not complete because later Judge calls returned HTTP 402 and the final retry was denied by the safety reviewer.
- Current worktree contains uncommitted Command Center, Presence, Runtime Dispatcher, UI, and test changes. Audit conclusions describe the current worktree, not only `HEAD`.

## Capability Resolver Status

| Capability | State | Evidence | Missing Piece | Priority |
| --- | --- | --- | --- | --- |
| Registry-driven capability resolution | LIVE | `fusiondesk/core/capability_resolver.py` joins mission intent, connector registry declarations, Reality Context reachability, RuntimeDispatcher mappings, permissions, approval policy, verification methods, fallback declarations, and last-verification evidence into one contract. | Intent matching remains deterministic and must expand alongside verified capability vocabulary. | HIGH |
| Resolver event lifecycle | LIVE | Real mission events now include `capability.discovery.started`, `capability.match.found`, `capability.selected`, `capability.unavailable`, `capability.fallback.selected`, and `capability.execution.ready`. | Events are still delivered to the current UI after synchronous execution. | MEDIUM |
| Resolver-to-seat routing | LIVE | Capability Resolution runs before Seat Assignment and passes required connector IDs into the existing `SeatAssignmentEngine`. | Seats remain routing metadata rather than durable workers. | HIGH |
| Resolver-to-runtime enforcement | LIVE | Compiled runtime steps carry `capability_id` and `capability_contract`; RuntimeDispatcher rejects non-executable or adapter-mismatched contracts and returns contract proof. | The workflow compiler still uses `_build_runtime_steps()` for step construction. | CRITICAL |
| Resolver evidence continuity | LIVE | The same resolution enters Judge context, mission proof, and persisted Flint mission memory. | Judge verification is still model-based rather than an independent contract validator. | CRITICAL |

### Newly Reachable Through The Canonical Path

The resolver now makes the live local, model, public-search, browser-control, and bounded engineering capabilities reliably selectable and enforceable: OpenRouter public-source discovery, safe HTTPS retrieval, model generation/routing/comparison, Judge verification, file search/read/write/patch, bounded process and focused test execution, repository inspection, Chrome CDP actions, coding rollback, Flint save/recall/retrieval, and loopback API reads when mission configuration is supplied.

Agent Reach research, GitHub remote reads, Polygon market data, RunPod jobs, social publishing, document processing, data analysis, and isolated untrusted-code execution remain unavailable or partial. Registration and credentials alone do not make them live.

## Universal Verification Status

| Capability | State | Evidence | Missing Piece | Priority |
| --- | --- | --- | --- | --- |
| Universal verification contract | LIVE | `fusiondesk/core/verification_contract.py` defines typed requests, evidence, results, failure reasons, five terminal states, confidence, timestamps, and event output. | Additional domain-specific verifiers are required as new runtime adapters become live. | CRITICAL |
| Filesystem verification | LIVE | File create/read/update/list execution must prove path existence and expected content; SHA-256 is checked when requested and remains recorded for all files. | Structured artifact validation for PDF, office documents, images, and databases. | HIGH |
| Shell and repository verification | LIVE | Safe-shell completion requires the executed command, zero exit code, captured stdout/stderr, and a recorded repository-inspection source. | Process isolation and richer repository result schemas. | HIGH |
| Model truth verification | LIVE | Every dispatched model/Judge step records requested, selected, and actual model plus fallback status and reason; response and runtime success are required. | Semantic factuality still depends on Judge quality and capability-specific expectations. | CRITICAL |
| Flint save/recall/retrieval verification | LIVE | Runtime memory steps, final mission-memory save/recall, and trusted semantic retrieval are verified. Retrieval proof requires scores, explanations, provenance, and trusted-only results. | Legacy semantic-memory backfill and privacy/retention policy enforcement. | HIGH |
| Evidence-gated mission completion | LIVE | RuntimeDispatcher downgrades unverified completion; Mission Runtime aggregates step and Flint results and exposes `verified_response` only for `VERIFIED` missions. | Approval-resume and durable asynchronous mission continuation. | CRITICAL |
| Verification event lifecycle | LIVE | Real execution emits `verification.started`, `verification.evidence.collected`, `verification.passed`, `verification.failed`, and `verification.requires_review`. | Events remain delivered after synchronous execution rather than streamed live. | MEDIUM |

The verification layer does not make a missing adapter reachable. It changes the completion guarantee for existing live execution paths: output is now a candidate result until its runtime evidence passes the applicable contract.

## Internet Intelligence Status

| Capability | State | Evidence | Missing Piece | Priority |
| --- | --- | --- | --- | --- |
| Provider-neutral research contract | LIVE | `fusiondesk/core/internet_intelligence.py` defines typed query, source, finding, result, provider-state, and provider-injection contracts. | Additional providers may implement the same contract later; none are required for the current path. | MEDIUM |
| OpenRouter public search discovery | LIVE | `OpenRouterWebSearchProvider` uses the current `openrouter:web_search` server tool with Exa, bounded result/tool-call count, domain filters, timeout, response limit, normalized citations, and explicit provider failures. Mission `research-the-design-md-capability-co-4fa37c90` supplied the successful external proof at `2026-07-15T17:54:39Z`. | Persist provider health across dashboard restarts; until the next live proof, a restarted process truthfully begins configured-but-unverified. | HIGH |
| Explicit public HTTPS retrieval | LIVE | `research.fetch_url` performs read-only GET with HTTPS enforcement, DNS/private-address rejection, redirect revalidation, timeout, response-size limit, content-type allowlist, extraction, hashing, and provenance. The final live mission retrieved five public sources. | DNS rebinding protection is validation-per-hop rather than IP pinning. | HIGH |
| Source extraction and normalization | LIVE | HTML, JSON, XML/text extraction records source ID, title, URL, domain, publication/retrieval time, source type, excerpt, SHA-256, freshness, trust tier, and retrieval method. | Broader document formats and richer author metadata. | MEDIUM |
| Evidence-backed synthesis | LIVE | `research.synthesize` permits FACT only with valid source IDs, downgrades unsupported FACT claims, emits UNKNOWN, records contradictions, and preserves original source evidence. | Consequential claims still need richer multi-source semantic comparison. | HIGH |
| Research verification | LIVE | Universal Verification requires read-only proof, exact query, nonempty provenance, source hashes, freshness, supported FACT references, and valid classifications. Failed or disconnected research cannot become verified completion. | None for current HTML/JSON/text/XML scope. | HIGH |
| Research-to-Judge handoff | LIVE | The final live mission passed five retrieved sources into Sonnet synthesis and Fable Judge arbitration. Both steps completed with verified runtime proof and no fallback. | Judge remains model-based rather than a deterministic factuality oracle. | HIGH |
| Verified research in Flint | LIVE | Verified record `research-research-the-design-md-capability-co-4fa37c90-step-01` was indexed as trusted and references the durable mission memory. Search snippets were retained only as discovery metadata. | Retention/privacy policy. | HIGH |

### Live Command Center Proof

Mission: `Research the DESIGN.md capability concept using current public information.`

- Command status: `complete`; mission state: `COMPLETED`.
- Mission ID: `research-the-design-md-capability-co-4fa37c90`.
- Provider: `openrouter_web_search`; exact query preserved unchanged.
- Discovery: five citations returned. Safe retrieval accepted the Google Labs DESIGN.md repository and README, Google Stitch, Atlassian, and getdesign.md; each records URL, domain, rank, retrieval timestamp, SHA-256, freshness, and source ID.
- Rejections: none in the final-code run.
- Verification: `research.search = VERIFIED`, confidence `1.0`; Judge = `VERIFIED`, confidence `1.0`; five evidence-backed FACT findings and no contradictions in the normalized research result. The Judge output separately labels FACT, INFERENCE, and UNKNOWN.
- Flint: trusted record `research-research-the-design-md-capability-co-4fa37c90-step-01`; durable mission file `flint/memory/missions/research-the-design-md-capability-co-4fa37c90.json`.
- Search model truth: requested `openai/gpt-4o-mini`, selected `openai/gpt-4o-mini`, actual `openai/gpt-4o-mini`, fallback `false`, reason empty.
- Synthesis/Judge actual models: `anthropic/claude-sonnet-5` and `anthropic/claude-fable-5`; both completed with one successful attempt and no fallback.

## Bounded Engineering Office Status

| Capability | State | Evidence | Missing Piece | Priority |
| --- | --- | --- | --- | --- |
| Repository inspection | LIVE | Existing repository and filesystem inspection contracts are reused; CodingRuntime adds mission-scope enforcement, baseline hashes, pre-existing-dirty detection, and persisted inspection evidence. | Richer symbol/dependency intelligence remains a separate capability. | HIGH |
| Repository-scoped coding workspace | PARTIAL_VERIFICATION_BLOCKED | `CodingRuntime` creates an allowlisted workspace, records baseline hashes and Git status, excludes `.env`, `.git`, secrets, and `phone/claude-screen-to-phone`, and persists evidence. Unit and integration coverage pass. | A final post-fix Command Center proof after provider budget is restored. | CRITICAL |
| Patch proposal | PARTIAL_VERIFICATION_BLOCKED | The canonical dispatcher creates a typed proposal, unified diff, risk level, expected test effect, approval requirement, and explicit deterministic/no-model model truth. The live mission proposed patch `patch-ab628cee8f94`. | Optional model-backed proposal generation is not part of this bounded fixture proof. | HIGH |
| Patch application | PARTIAL_VERIFICATION_BLOCKED | CodingRuntime enforces file/line/byte limits, validates scope, captures before/after hashes, rejects unexpected files, reads back changes, and persists proof. Mission `create-an-isolated-coding-proof-work-4cc49b99` applied the expected one-line fix. | Final post-fix Command Center completion after the latest rollback-cleanup hardening. | CRITICAL |
| Diff verification | PARTIAL_VERIFICATION_BLOCKED | The live mission verified the actual diff against the declared one-file change and recorded no unexpected files. Verification Contract rejects missing hashes, missing diffs, or undeclared scope. | Repeat inside a fully completed post-fix mission. | HIGH |
| Bounded targeted test execution | PARTIAL_VERIFICATION_BLOCKED | `test.run` allowlists focused pytest/unittest commands, disables bytecode writes, enforces timeout and output limits, and records command, exit code, stdout/stderr, duration, and evidence hash. The live mission captured expected exit codes 1 then 0. | Process-level CPU/memory/network isolation remains separate from command and workspace bounds. | HIGH |
| Verified rollback | PARTIAL_VERIFICATION_BLOCKED | Rollback unit tests pass and the live mission restored both fixture files to their exact baseline SHA-256 values with no unresolved files. The mission-level verifier initially rejected the untracked evidence directory; `.gitignore` now excludes it. | Repeat the complete Command Center proof after provider/safety blockers clear. | CRITICAL |
| Bounded Judge review | PARTIAL_VERIFICATION_BLOCKED | Judge input is deterministically compressed to a 20,000-byte budget, preserves failure evidence and artifact references, and caps output at 768 tokens. A live Fable call succeeded with no fallback before the output cap was reduced; later calls reached Fable but returned HTTP 402. | Provider credits plus a final proof using the current 768-token ceiling. | HIGH |
| Commit and push | BLOCKED BY APPROVAL | CodingRuntime does not expose commit or push operations. The mission contract forbids both. | Explicit authenticated human approval and a separately bounded Git write contract if this capability is acquired later. | MEDIUM |

## Executive Pipeline Audit

| Stage | Implemented? | Tested? | Reachable? | Failure Handling | Missing Pieces | State |
| --- | --- | --- | --- | --- | --- | --- |
| Command Center UI | Yes. `dashboard/static/index.html` submits `executiveForm` to `/api/executive/commands`. | Yes: dashboard persistence, Executive, and execution-accessibility tests. | Yes through the running server. | Displays API errors; session state is persisted. | Legacy hidden chat and alternate command endpoints remain; mission progress is returned after synchronous execution rather than streamed as each runtime event occurs. Current redesign is uncommitted. | PARTIAL |
| Executive Command Center | Yes. Observe, decide, delegate, execute, verify, learn, report, and command-memory methods exist. | Yes: `tests/test_executive_command_center.py`. | Yes through `/api/executive/commands`, `/api/chat`, `/api/command`, and remote routes. | Failed missions become `needs_review`. | No durable queue, cancellation, retry policy, or approval-resume lifecycle. A top-level unexpected exception is not converted into a persistent command incident by the Executive itself. | PARTIAL |
| Reality Context | Yes. Full self-audit and bounded capability-access collection exist with secret redaction. | Yes: Reality Context, exclusions, validation-state, and execution-accessibility tests. | Yes inside every Executive command; full evidence is collected for scoped self-audits. | Collector failures and timeouts are structured instead of fabricated. | Normal missions receive capability access rather than a full environment snapshot by design. Public-source truth depends on the configured Internet Intelligence provider and safe retrieval path. | LIVE |
| Mission Runtime | Yes. Mission creation, classification, workflow generation, execution, Judge, proof, save, and recall exist. Direct bypass is blocked. | Yes: mission, lifecycle, and runtime-dispatcher tests. | Yes only through Executive Command Center. | Step failure stops the mission and records durable `FAILED` evidence; timeouts and approvals are structured. | Workflow generation remains phrase/rule based, and runtime execution is still synchronous within one worker. | PARTIAL |
| Mission Lifecycle | Yes. Durable states, atomic persistence, checkpoints, resume, approval decisions, cancellation, dependencies, and restart recovery exist. | Yes: `tests/test_mission_lifecycle.py`. | Yes through Mission Runtime without a duplicate execution path. | Ambiguous interrupted side effects fail safely; verified completed steps are not rerun. | Cross-process ownership lease, external timeout scheduler, approval identity authentication, and multi-process restart soak testing. | PARTIAL |
| Capability Resolution | Yes. `CapabilityResolver` owns intent requirements, normalized contracts, truthful path selection, declared fallback, runtime binding, and resolver events. | Yes: `tests/test_capability_resolver.py` plus mission, dispatcher, Executive, Reality Context, and accessibility integration tests. | Yes before Seat Assignment in every Executive mission. | Unregistered, missing-adapter, missing-credential, disabled, and adapter-mismatched capabilities stop with structured evidence. | Runtime step construction remains a phrase-based compiler; most of the 68 skills still lack executable workflow templates and adapters. | LIVE |
| Skill Registry | Yes: 68 validated skill definitions and trigger matching. | Yes: registry validator and skill-specific tests. | Reachable by SeatAssignmentEngine. | Unsupported skill falls back with warnings. | Most skills describe model/tool requirements but have no workflow compiler or runtime adapter. Input/output schemas are not enforced during execution. | REGISTERED ONLY |
| Seat Assignment | Yes. It selects skills, modes, connectors, seats, active model profiles, reasons, and confidence. | Yes: coding, trading, marketing, research, costs, inactive models, keyword boundaries, DeepSeek, and Fable tests. | Yes through missions and `/api/fusiondesk/assign`. | Missing or inactive models fall back to active profiles with warnings. | Seats are routing metadata, not persistent workers. Task-level seat records can imply more work than the runtime actually performs. | LIVE |
| RuntimeDispatcher | Yes for workspace files, narrow safe shell, Chrome CDP browser control, bounded coding/tests/rollback, OpenRouter model/Judge/search, memory, loopback GET, and Internet Intelligence research. | Yes: runtime-dispatcher, browser, coding, Internet Intelligence, verification, and execution-accessibility tests. | Yes through Mission Runtime. | Exceptions become failed steps with proof; path escape, unsafe shell, provider-state, browser safety, coding scope, test allowlist, and unsafe public-network protections exist. | No generic connector plugin loader, isolated sandbox, remote GitHub, market, GPU, document, data-analysis, or social adapters. | LIVE |
| Tool / Model / Connector Runtime | OpenRouter and bounded local runtimes are implemented. | Yes for OpenRouter failover and bounded local operations. | Partially. 13 of 75 declared low-level capabilities are live. | OpenRouter retries active candidates; unavailable connectors fail truthfully. | 61 declared capabilities have no executable adapter. Credentials are also missing for Agent Reach, Polygon, GitHub, RunPod, and social platforms. | PARTIAL |
| Judge | A dedicated Judge path prefers Fable 5 and falls back safely; its runtime evidence and model truth must now verify. | Yes: hard failure, soft refusal, final-answer source, token-cap, and universal verification tests. | Yes; model output cannot complete a mission without a verified Judge step. | Hard failures, soft refusals, missing responses, and missing model truth fail or fall back with evidence. | Judge semantic quality remains model judgment rather than a deterministic factuality oracle. | PARTIAL |
| Flint Memory | Mission and Executive JSON writes, exact-ID recall, trusted semantic ranking, conflict records, session memory, and trading memory exist. Verified semantic context is retrieved before mission planning. | Yes for save, exact recall, ranked retrieval, trust gating, conflict preservation, mission persistence, and runtime proof verification. | Yes through Mission Runtime and `memory.retrieve` in RuntimeDispatcher. | Unverified model text is excluded from trusted recall; malformed records are skipped; conflicting evidence creates a separate unresolved contradiction record without mutating sources. | Legacy memories need backfill; privacy, retention, stale-memory, and cross-scope authorization policies remain. | PARTIAL |
| Verified Response | Mission proof now aggregates typed verification for RuntimeDispatcher steps and Flint memory, including normalized model truth. | Yes: `tests/test_verification_contract.py` plus mission and dispatcher regressions. | Yes after all required evidence reaches `VERIFIED`. | Missing/contradictory evidence yields `FAILED`, `UNVERIFIABLE`, or `REQUIRES_HUMAN_REVIEW`; `verified_response` remains empty. | Artifact-specific semantic validators remain absent for most generated deliverables. | LIVE |

## Model Truth

### Latest Verified Mission

| Field | Value |
| --- | --- |
| User-requested model | None; the user requested an outcome, not a model. |
| Selected draft seat/model | `builder` / `claude-sonnet` |
| Actual draft provider model | `anthropic/claude-sonnet-5` |
| Selected Judge seat/model | `judge` / `claude-fable-5` |
| Actual Judge provider model | `anthropic/claude-fable-5` |
| Fallback used | `false` |
| Fallback reason | None |
| Mission status | `complete` |
| Flint recall | Successful |

### Model Capability Matrix

| Capability | State | Evidence | Missing Piece | Priority |
| --- | --- | --- | --- | --- |
| OpenRouter gateway | LIVE | `OpenRouterConnector` executes and streams active registry models; current process records successful calls. | Usage/cost accounting is only estimated or marked Not Connected. | HIGH |
| Claude Sonnet via OpenRouter | LIVE | Latest mission used `anthropic/claude-sonnet-5` successfully as draft model. | Provider health should be periodically revalidated rather than inferred indefinitely from one process record. | MEDIUM |
| Claude Fable 5 Judge | LIVE | Latest mission used `anthropic/claude-fable-5`; 4,096-token cap and fallback tests pass. | Independent evidence verification beyond model arbitration. | HIGH |
| GPT-4o / GPT-4o Mini | REGISTERED ONLY | Both are active and executable in `models.json`; no successful current-process call is recorded. | Live health request and persisted provider-health evidence. | MEDIUM |
| Gemini 2.5 Flash | REGISTERED ONLY | Active executable model and fallback candidate; no successful current-process call is recorded. | Live health request and persisted provider-health evidence. | MEDIUM |
| DeepSeek Chat | REGISTERED ONLY | Active executable profile and risk-checker preference; no successful current-process call is recorded. | Live health request and persisted provider-health evidence. | MEDIUM |
| Local Qwen service | PARTIAL | `/health` reports local Qwen `ok`, but model registry marks `qwen-local` offline and canonical ordinary chat bypasses it. | A deliberate, bounded local-model adapter and health policy, or explicit removal from executable expectations. | LOW |
| Opus / GPT-5 / GLM | REGISTERED ONLY | Profiles exist, but statuses are `needs_health_check` or `unsupported`; inactive models cannot execute. | Verified provider IDs and health evidence before activation. | LOW |
| Claude Code CLI runtime | MISSING ADAPTER | CLI helper exists and health can report availability, but `/claude` routes into Executive model execution and never calls the helper. | A bounded RuntimeDispatcher coding adapter with approval, workspace, timeout, and proof contracts. | HIGH |
| Codex CLI runtime | MISSING ADAPTER | CLI helper exists and health can report availability, but `/codex` routes into Executive model execution and never calls the helper. | A bounded RuntimeDispatcher coding adapter with approval, workspace, timeout, and proof contracts. | HIGH |

## Tools and Runtime Capabilities

| Capability | State | Evidence | Missing Piece | Priority |
| --- | --- | --- | --- | --- |
| Workspace filesystem read/list | LIVE | RuntimeDispatcher resolves paths inside the workspace and returns file/hash proof. | Structured parsers for non-text artifacts. | HIGH |
| Workspace filesystem write/update | LIVE | Real write/update adapters exist with SHA-256 proof and path confinement. | Patch-level conflict handling and schema-aware edits. Sensitive writes remain approval-gated. | HIGH |
| Safe shell | PARTIAL | `pwd`, `ls`, `cat`, and read-only Git commands execute with exit-code/stdout/stderr proof. | A policy-based command catalog, resource limits, and isolated execution. | HIGH |
| Repository inspection | LIVE | Read-only Git status/log/diff/rev-parse and root listing are executable and tested. | Remote repository access and richer code graph/search. | HIGH |
| Browser open | LIVE | macOS `open` is wired and reported reachable. | This launches a URL only; it does not inspect or control the page. | MEDIUM |
| Browser inspection/click/type/scroll/screenshot/verify | LIVE | Chrome CDP actions execute through RuntimeDispatcher and each requires action-specific Verification Contract evidence. | Cross-process leases and authenticated approval identity. | HIGH |
| Public web search | LIVE | `OpenRouterWebSearchProvider` is registry-backed, credentialed through `OPENROUTER_API_KEY`, resolver-selected, dispatcher-executed, and externally verified with five citations in the live Command Center mission. | Provider health is process-local; a restart requires a new live proof before Reality Context reports LIVE. | HIGH |
| Explicit public source reading | LIVE | Native read-only HTTPS retrieval, extraction, provenance, freshness, evidence verification, Judge context, and Flint indexing are implemented, tested, and proven against five public URLs. | Add stronger DNS pinning and richer document formats. | HIGH |
| Coding implementation | PARTIAL_VERIFICATION_BLOCKED | `CodingRuntime` provides repository-scoped inspect, patch proposal/application, diff inspection, rollback, closure, evidence, and Verification Contract integration through the canonical RuntimeDispatcher path. | Final post-fix Command Center proof; isolated execution and optional coding-model generation remain separate capabilities. | CRITICAL |
| Test execution | PARTIAL_VERIFICATION_BLOCKED | `test.run` is mapped through RuntimeDispatcher to a focused, allowlisted test adapter with timeout, output limits, exit-code proof, and Verification Contract enforcement. Live proof recorded an expected failure followed by a pass. | Final post-fix mission proof and host-level CPU/memory/network isolation. | CRITICAL |
| Document processing | MISSING ADAPTER | No PDF, DOCX, spreadsheet, OCR, or document-ingestion runtime exists in FusionDesk. | Typed document adapters and artifact-specific verification. | MEDIUM |
| Data analysis | MISSING ADAPTER | No dataset loader, query, statistics, or chart runtime exists in the canonical path. | Typed tabular-data adapter, calculation proof, and output validation. | MEDIUM |
| Local loopback API GET | PARTIAL | Adapter is restricted to localhost and has structured HTTP errors. | Mission-specific URL is required; no generic authenticated API action contract exists. | MEDIUM |
| Local execution runtime | LIVE | Filesystem, safe shell, memory, loopback GET, browser open, and model calls execute locally. | Durable worker lifecycle and process isolation. | HIGH |
| Sandbox runtime | MISSING ADAPTER | Workspace path checks and shell allowlists are controls, not process isolation. | Isolated execution environment with CPU, memory, time, network, and filesystem policy. | CRITICAL |
| API execution runtime | PARTIAL | OpenRouter POST and localhost GET are implemented. | Generic connector invocation contract, authenticated request policies, retries, rate limits, and proof normalization. | HIGH |

## Connector Matrix

| Capability | State | Evidence | Missing Piece | Priority |
| --- | --- | --- | --- | --- |
| GitHub remote connector | MISSING ADAPTER | Five GitHub capabilities are registered; no implementation invokes GitHub. | Read-only repo/search/issue/PR adapter and credential. Write actions must be separately approval-gated. | HIGH |
| Polygon market data | MISSING ADAPTER | Four market capabilities are registered; TradeMaster live requests return unavailable. | Timestamped market-data adapter and credential with stale-data safeguards. | HIGH |
| RunPod | MISSING ADAPTER | Five GPU/job capabilities are registered; media execution returns unavailable. | Cost-aware job adapter, credential, artifact verification, stop/recovery, and approval gates. | LOW |
| Agent Reach internet intelligence | MISSING ADAPTER | Sixteen source capabilities are registered; no adapter exists and credential is missing. | Search/read adapter with source provenance, citations, and freshness. | CRITICAL |
| OpenRouter web search | LIVE | One native adapter exposes `research.search`; successful citation discovery plus safe source retrieval changed Reality Context to `LIVE_AND_REACHABLE`. HTTP 401/403, 429, timeouts, malformed responses, and disabled/missing configuration have explicit states. | Persist rate/health telemetry and add account-level budget controls. | HIGH |
| Telegram | MISSING CONFIGURATION | Bot service and Executive routing exist; health reports token configured but no allowed chat ID, so service is correctly disabled. | Set and verify the owner's allowed chat ID, then test authorization and restart behavior. | MEDIUM |
| Instagram/Facebook/LinkedIn/Threads/YouTube/TikTok | MISSING ADAPTER | 24 capabilities are explicitly reported as placeholders. | Platform adapters, credentials, account boundaries, idempotency, analytics schemas, and mandatory publish approval. | LOW |
| Local filesystem connector | LIVE | Five registered capabilities are live; test execution is not wired. | Add bounded `test.run` and distinguish safe reads from approval-gated writes. | CRITICAL |
| Browser session | LIVE | Command Center mission `open-the-approved-local-fusiondesk-b-7e223220` created and closed isolated Chrome CDP session `browser-bb1d3fb4c1c3`; both actions verified. | Cross-process ownership lease; sessions are restart-required after process loss. | HIGH |
| Browser navigation | LIVE | Local fixture and public mission `run-a-public-browser-read-only-proof-93b7ff63` verified requested/final URLs, title, load, redirect policy, and timestamps. | Persist navigation telemetry across restarts. | MEDIUM |
| Browser inspection and text extraction | LIVE | Local proof captured heading `FusionDesk Browser Control Proof`, initial status `Browser proof ready`, accessibility/DOM evidence, source URL, title, timestamp, and content hash. Public proof captured `Example Domain`. | Richer semantic region extraction for complex applications. | MEDIUM |
| Browser click | LIVE | Local proof uniquely resolved `Run browser proof`, clicked it, and verified visible status changed to `Browser proof completed`; ambiguous and disabled targets fail in `tests/test_browser_runtime.py`. | Broader application-specific expected-state policies. | MEDIUM |
| Browser type | LIVE | Local proof entered exactly `FusionDesk browser execution proof`, verified the field value, and proved no submission; external typing remains approval-gated and secret entry blocked. | Authenticated approval identity for approved external typing. | HIGH |
| Browser scroll | LIVE | Local proof executed a controlled scroll and retained a post-action rendered observation; Verification Contract passed. | Element-scoped scrolling and expected-position policies. | LOW |
| Browser screenshot | LIVE | Local proof recorded initial SHA-256 `882fb910da60018d52d7a46ec22c3c3f1ac4f623e3ce66109b29cb1f1299dbc7` and final SHA-256 `61588e52800937a3fcefbe439c6a6b4c005bbfd0d5e277231ee82dc38d83e6ab`; both PNG files are nonempty. | Retention and evidence quota policy. | MEDIUM |
| Browser approval-gated external actions | PARTIAL | Consequential clicks and external typing stop at a durable approval checkpoint. Upload, download, submission, login-secret entry, payment, publishing, and destructive actions are excluded. | Authenticated approval identity remains required. | CRITICAL |
| Browser session recovery | PARTIAL | Lifecycle persists session/action/evidence metadata and classifies lost sessions as restart-required; interrupted clicks fail safely and are never replayed. | Reviewed new-session continuation from a restart-required checkpoint. | HIGH |

## Memory and Judge Matrix

| Capability | State | Evidence | Missing Piece | Priority |
| --- | --- | --- | --- | --- |
| Flint write | LIVE | Mission, Executive, execution-proof, session, and trading records are written to real files. | Retention, schema migration, and transaction boundaries. | HIGH |
| Flint exact recall | LIVE | Mission recall by ID/path is tested and the latest live mission was recalled. | Broader project/user retrieval. | HIGH |
| Flint long-term retrieval | PARTIAL | `FlintRetrieval` stores immutable semantic records, ranks trusted records with deterministic relevance scores and explanations, preserves provenance/evidence hashes, creates separate contradiction records, and supplies bounded context before planning. `tests/test_flint_retrieval.py` verifies the path. | Backfill verified legacy missions and enforce privacy, retention, stale-memory, and cross-scope authorization policies. | HIGH |
| Judge arbitration | LIVE | Dedicated Fable-first route returns the final answer and records actual model/fallback data. | Periodic live health and cost evidence. | HIGH |
| Judge fallback handling | LIVE | Hard failure and soft-refusal fallback tests pass; verification records requested, selected, actual, fallback status, and derived failure reason. | Provider-native structured failure codes would improve fallback diagnostics. | HIGH |
| Evidence checking | LIVE | Universal contracts compare completion claims to filesystem, shell, repository, model, Judge, and memory proof; non-empty output alone is unverified. | Add semantic and artifact-specific validators as document, data, coding, browser, and research adapters become live. | CRITICAL |
| Human approval gate | PARTIAL | Sensitive steps become `waiting_for_approval` and do not execute. | Persisted approve/reject/resume API and idempotent continuation from the stopped step. | CRITICAL |

## Low-Level Runtime Count

The count below comes directly from the running `/api/capabilities/access` endpoint. Resolver wiring changes orchestration reachability, not low-level adapter count.

| Runtime State | Count | Interpretation |
| --- | ---: | --- |
| LIVE_AND_REACHABLE | 26 | Current-process live model/local capabilities plus verified public search, browser control, URL retrieval, extraction, synthesis, Judge, and Flint retrieval as reported by Reality Context. |
| WIRED_BUT_MISSING_CONFIGURATION | 1 | Loopback GET requires a mission-supplied endpoint. |
| UNKNOWN | 1 | A wired capability has no successful current-process proof or dedicated reachability classification. |
| REGISTERED_BUT_NOT_WIRED | 32 | Registry declarations with no RuntimeDispatcher adapter. |
| PLACEHOLDER | 24 | Social capability declarations intentionally excluded from executable state. |
| Total | 84 | All low-level capabilities reported by the current capability-access contract. |

Missing credentials are secondary blockers for Agent Reach, Polygon, GitHub, RunPod, and every social connector. Adding credentials alone would not make those capabilities live because their adapters are also missing.

## Top 10 Executive Blockers

1. **No generic workflow compiler.** The resolver can select and validate capability contracts, but most skills still cannot compile those contracts into executable runtime steps without hardcoded phrase branches.
2. **External operational connectors remain absent.** GitHub remote reads, market data, GPU jobs, document/data runtimes, and social systems have no executable adapters.
3. **Approval identity is not authenticated.** Durable approval resume exists, but actor identity needs a stronger authorization boundary.
4. **Semantic verification is incomplete.** Runtime truth is enforced, but generated claims and domain-specific artifacts still need deterministic validators.
5. **Mission lifecycle hardening remains.** Durable pause/resume/recovery/cancellation exist, but there is no cross-process ownership lease, external timeout scheduler, or multi-process soak proof.
6. **Flint governance is incomplete.** Trusted retrieval is live, but legacy backfill, privacy, retention, stale-memory, and cross-scope authorization policies are not complete.
7. **Engineering execution is incomplete.** Claude Code/Codex helpers are orphaned, `test.run` is missing, and there is no isolated coding runtime.
8. **Browser automation is only URL launch.** Fusion cannot inspect, click, type, capture, or verify browser outcomes.
9. **Verification coverage cannot exceed runtime coverage.** Missing browser-control, coding, test, document, data, and external connector adapters also lack executable evidence collectors.
10. **The visible event stream is reconstructed after synchronous execution.** Presence events are real, but the primary UI does not receive them live as execution progresses.

## Fusion Law Check

| Recommendation | What capability does Fusion gain? | Law Alignment |
| --- | --- | --- |
| Extend the resolver with a contract-driven workflow compiler | Fusion can turn arbitrary resolved capability sets into validated dependency-ordered runtime steps. | One capability, one owner, one execution path. |
| Persist public-search health and enforce request budgets | Fusion can preserve provider truth across restarts and control OpenRouter search spend without weakening evidence requirements. | Import capability, not repository. |
| Add approval resume | Fusion can safely continue sensitive work after explicit human authorization. | Truth and human control. |
| Extend universal verification with domain validators | Fusion can validate generated claims and specialized artifacts beyond runtime success. | Every result represents real evidence. |
| Harden durable mission ownership | Fusion can coordinate long-running work across processes without duplicate execution. | Fusion is a presence, not a script. |
| Add Flint retrieval | Fusion can recall relevant verified decisions and lessons across missions. | Continuity grounded in memory. |
| Add bounded coding and test adapters | Fusion can change code and prove it works through the canonical path. | Runtimes execute; Fusion orchestrates. |
| Add browser control | Fusion can inspect and verify real web state rather than only opening URLs. | Every visual/action maps to a real event. |
