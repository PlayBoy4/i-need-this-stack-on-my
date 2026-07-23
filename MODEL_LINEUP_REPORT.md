# FusionDesk Model Lineup Audit

**Audit date:** 2026-07-22  
**Decision state:** PROPOSAL ONLY - REGISTRY CHANGES REQUIRE APPROVAL

## Executive Summary

FusionDesk has seven remote execution models with persisted successful health probes from 2026-07-19 and one disabled local model. The lineup is operational, but it is not current:

- `deepseek/deepseek-chat` must be replaced before DeepSeek retires the identifier on 2026-07-24.
- `anthropic/claude-opus-4.7` is healthy but superseded by Opus 4.8.
- GPT-4o and GPT-4o Mini remain reachable but are no longer appropriate defaults for frontier planning or coding.
- Gemini 2.5 Flash remains a defensible production researcher until Gemini 3.6 Flash is qualified inside FusionDesk.
- Claude Sonnet 5 should remain the planner.
- Claude Fable 5 should remain available for highest-difficulty work, but it should not always judge another Anthropic worker.
- Kimi K3 is a credible hosted canary for long-horizon coding and repository work. It is too new and too concentrated on one provider to become a default before qualification. Its full weights were announced for release on 2026-07-27, after this audit.
- `qwen-local` is not an exact model identity and has no live adapter. It must remain ineligible.

The recommended target is a tiered lineup: inexpensive current models for discovery, balanced frontier models for building and planning, cross-family judging, and explicit canary entries for new models. No candidate should become production-eligible until it passes FusionDesk health probes and seat-specific evaluations.

## Audit Method

Evidence is ranked in this order:

1. FusionDesk persisted health probes and exact execution records.
2. FusionDesk registry, profiles, seats, routes, and cost policy.
3. Official model-provider documentation.
4. OpenRouter model and provider pages, because OpenRouter is FusionDesk's existing remote execution adapter.

Provider benchmarks are directional evidence, not proof that a model performs well in FusionDesk. This audit did not run paid candidate probes or seat-specific model benchmarks. Latency is especially workload- and provider-dependent; current-model latency below is one FusionDesk probe, while candidate latency is unqualified unless stated otherwise.

## Current Lineup

Persisted qualification source: `dashboard/runtime/model_health.json`. Registry source: `fusiondesk/registry/models.json`. Seat source: `fusiondesk/registry/seats.json`.

| Seat / role | Current profile | Exact provider model | Fusion state | Probe latency | Assessment | Decision |
|---|---|---|---|---:|---|---|
| Scout | `deepseek-chat` | `deepseek/deepseek-chat` | Healthy on 2026-07-19 | 1,643 ms | Cheap and reachable, but the identifier is scheduled for retirement on 2026-07-24. | **REPLACE** |
| Researcher | `gemini-2.5-flash` | `google/gemini-2.5-flash` | Healthy on 2026-07-19 | 568 ms | Fast, reliable local evidence, 1M context, and low cost. Older than current Gemini options but still a sound production baseline. | **KEEP + ADD CANARY** |
| Builder | `gpt-4o-mini` | `openai/gpt-4o-mini` | Healthy on 2026-07-19 | 750 ms | Very cheap and fast, but a 2024 128K model is underpowered for the primary implementation seat. | **REPLACE; RETAIN AS UTILITY** |
| Planner | `claude-sonnet` | `anthropic/claude-sonnet-5` | Healthy on 2026-07-19 | 2,061 ms | Current, 1M context, strong coding/agentic positioning, and balanced price. | **KEEP** |
| Judge | `claude-fable-5` | `anthropic/claude-fable-5` | Healthy on 2026-07-19 | 4,061 ms | Highest-cost model in the lineup and suitable for difficult arbitration. It is not independent when the worker is Anthropic. | **KEEP AS JUDGE ALTERNATE / NUCLEAR** |
| Nuclear | `claude-opus` | `anthropic/claude-opus-4.7` | Healthy on 2026-07-19 | 1,375 ms | Reachable but superseded by Opus 4.8; Fable 5 is the stronger Anthropic escalation already present. | **REPLACE** |
| Local | `qwen-local` | `qwen-local` | Offline, unconfigured, ineligible | N/A | Not an exact model, runtime, quantization, or launch contract. This is a capability label, not an executable mapping. | **KEEP DISABLED; REDEFINE LATER** |
| Unassigned fallback | `gpt-4o` | `openai/gpt-4o` | Healthy on 2026-07-19 | 1,899 ms | Reachable but old, 128K, and poor value relative to newer balanced models. | **REPLACE** |

### Registry Truth Gaps

1. Every remote entry says `status: untested` in `models.json`, while persisted qualification makes each effectively `healthy` and production-eligible. The two fields describe different layers but appear contradictory to operators.
2. `routes.json` references a `strategist` seat that does not exist in `seats.json`.
3. `costs.json` names `gpt5` and `opus48`, but neither name maps to a current execution entry. Its percentages are policy aspirations, not measured usage.
4. Profile strength scores are hand-authored metadata and are not tied to reproducible FusionDesk evaluations.
5. `claude-haiku`, `gemini-2.5-pro`, and `godmode-local` are profile-only or unconfigured and cannot be seated truthfully.
6. The fallback chain is mostly older than the recommended lineup and must be migrated atomically with model entries.

## Candidate Lineup

Prices are list prices per one million input/output tokens where available. API support means compatibility with FusionDesk's current OpenRouter execution path, not merely existence of a vendor API.

| Candidate | Reasoning / coding | Latency | Context | Cost | Reliability evidence | API support | Recommendation |
|---|---|---|---:|---:|---|---|---|
| DeepSeek V4 Flash (`deepseek/deepseek-v4-flash`) | Strong low-cost reasoning and coding; DeepSeek says it approaches V4 Pro and matches it on simple agent tasks. | Fast-oriented; provider-dependent | 1M | From $0.084 / $0.168 | Many OpenRouter providers; no Fusion probe yet | Exact OpenRouter slug available | **REPLACE scout** after probe |
| GPT-5.6 Luna (`openai/gpt-5.6-luna`) | Stronger current-generation coding and reasoning than GPT-4o Mini; intended for cost-sensitive, latency-sensitive work. | Fast tier; unqualified locally | 1.05M | $1 / $6 | OpenAI API and OpenRouter available; no Fusion probe | Exact OpenRouter slug available | **REPLACE builder default** after evaluation |
| GPT-5.6 Terra (`openai/gpt-5.6-terra`) | Balanced frontier coding, reasoning, and agentic work; stronger escalation than GPT-4o. | Balanced; OpenRouter observations vary | 1.05M | $2.50 / $15 | OpenAI API and OpenRouter available; no Fusion probe | Exact OpenRouter slug available | **ADD engineering escalation** |
| GPT-5.6 Sol (`openai/gpt-5.6-sol`) | OpenAI's strongest GPT-5.6 coding/reasoning tier and a strong cross-family judge candidate. | Slower premium tier | 1.05M | $5 / $30 | OpenAI API and OpenRouter available; no Fusion probe | Exact OpenRouter slug available | **ADD judge primary / nuclear alternate** |
| Gemini 3.6 Flash (`google/gemini-3.6-flash`) | Current fast long-context candidate for research and multimodal synthesis. | Unknown in Fusion | 1.05M | $1.50 / $7.50 | Released 2026-07-21; one OpenRouter provider and insufficient uptime history | Exact OpenRouter slug available | **ADD research canary; do not replace yet** |
| Claude Sonnet 5 (`anthropic/claude-sonnet-5`) | Frontier planning, coding, agents, and professional work. | 2,061 ms in Fusion probe | 1M | $2 / $10 via OpenRouter | Healthy in Fusion | Existing adapter and exact slug | **KEEP planner** |
| Claude Opus 4.8 (`anthropic/claude-opus-4.8`) | Strong long-horizon orchestration and complex coding; current Opus release. | Moderate; multiple providers | 1M | $5 / $25 | Multiple providers with recent high uptime; no Fusion probe | Exact OpenRouter slug available | **ADD alternate; retire 4.7** |
| Claude Fable 5 (`anthropic/claude-fable-5`) | Anthropic's highest-difficulty long-running work model; strong arbitration and synthesis. | 4,061 ms in Fusion probe | 1M | $10 / $50 | Healthy in Fusion; current OpenRouter provider table showed weak public availability at audit time | Existing adapter and exact slug | **KEEP for highest-difficulty work** |
| Kimi K3 (`moonshotai/kimi-k3`) | 2.8T MoE, native vision, long-horizon coding, repository navigation, and tool orchestration. Kimi states it still trails Fable 5 and GPT-5.6 Sol overall. | Unknown in Fusion | 1M | $3 / $15 | Released 2026-07-16; one OpenRouter provider; no Fusion probe | Exact OpenRouter slug and Kimi API available | **ADD builder/research canary only** |
| Qwen3 Coder Next / Qwen3 Coder 30B-A3B | Open-weight coding-agent candidates with more exact identities than `qwen-local`. | Hardware-dependent | Model-dependent | Self-hosting cost | No local adapter, hardware qualification, or Fusion probe | Hosted OpenRouter paths exist; local path does not | **EVALUATE for local; remain disabled** |
| GPT-OSS 20B | Open-weight compact reasoning candidate; potentially suitable for a bounded local runtime. | Hardware-dependent | 131K class | Self-hosting cost | No local adapter or Fusion probe | Not served by OpenAI API; third-party/local runtime required | **EVALUATE for local; remain disabled** |

## Benchmark Rationale

### What the evidence supports

- OpenAI reports GPT-5.6 Sol, Terra, and Luna as materially stronger coding-agent models than Opus 4.8, with Sol and Terra around or above Fable 5 on its cited coding index. These are vendor-published results and require FusionDesk reproduction before promotion.
- DeepSeek V4 Flash is the least risky urgent migration because DeepSeek explicitly directs API users from `deepseek-chat` to `deepseek-v4-flash` or `deepseek-v4-pro`, and OpenRouter already exposes the exact Flash slug across many providers.
- Sonnet 5 is already current, healthy, and correctly identified. Replacing it without a Fusion-specific planner benchmark would reduce evidence quality.
- Gemini 3.6 Flash and Kimi K3 are too new for default production seating. Their context and capability are attractive, but a single provider and little uptime history increase operational risk.
- Fable 5 is expensive but already proven reachable in FusionDesk. It should be invoked selectively, not used for every routine judgment.
- Opus 4.8 is a direct, current replacement candidate for 4.7, but maintaining both Fable 5 and Opus 4.8 as permanent premium seats is difficult to justify without workload evidence.

### Required FusionDesk evaluation suite before migration

Each candidate should run the same bounded, versioned evaluation set:

1. Repository inspection with exact file citations and no invented paths.
2. Small implementation with tests and `git diff --check` evidence.
3. Long-context research with source attribution and contradiction handling.
4. Tool-call adherence, including malformed tool recovery.
5. Verification judgment against known-pass and known-fail evidence bundles.
6. Structured-output conformance.
7. Latency, token usage, cost, provider, requested/selected/actual model, and fallback truth.
8. Three repeated runs for reliability, not one successful response.

Promotion threshold should be seat-specific. A cheaper scout can tolerate lower synthesis quality; a Judge cannot tolerate unsupported conclusions or same-family independence violations.

## Seat Recommendations

### Scout - REPLACE

**Current:** `deepseek/deepseek-chat`  
**Target:** `deepseek/deepseek-v4-flash`

This is the only deadline-driven migration. DeepSeek says the old identifier becomes inaccessible on 2026-07-24. V4 Flash preserves the low-cost role, expands context to 1M, and is available through the existing OpenRouter adapter. Probe the exact slug, run repository-inspection/tool-call tests, then replace it before the retirement date.

### Researcher - KEEP + ADD

**Current production:** `google/gemini-2.5-flash`  
**Canary:** `google/gemini-3.6-flash`

Gemini 2.5 Flash has the best measured latency in the current lineup and a healthy local probe. Keep it until 3.6 Flash accumulates provider history and passes long-context citation, multimodal, and retrieval tests. Do not treat a newer version number as proof of better FusionDesk research behavior.

### Builder - REPLACE

**Current:** `openai/gpt-4o-mini`  
**Target default:** `openai/gpt-5.6-luna`  
**Escalation:** `openai/gpt-5.6-terra`  
**Canary:** `moonshotai/kimi-k3`

GPT-4o Mini should remain available for extraction, classification, and trivial edits, but not own the primary coding seat. Luna is the cost-aware default; Terra is for harder engineering. Kimi K3 should be evaluated specifically on long repository sessions and screenshot-to-frontend work, but its newness and single-provider path rule out immediate default use.

### Planner - KEEP

**Current:** `anthropic/claude-sonnet-5`

Sonnet 5 is current, healthy, and aligned with architecture, orchestration, and coding. Keep it until a candidate beats it on a reproducible FusionDesk planning suite that measures capability selection, constraint preservation, risk identification, and executable plan quality.

### Judge - REPLACE DEFAULT POLICY, KEEP MODEL

**Primary when worker is Anthropic:** `openai/gpt-5.6-sol`  
**Primary when worker is OpenAI:** `anthropic/claude-fable-5`  
**Lower-cost alternate:** `anthropic/claude-opus-4.8`

The Judge must be independent when another healthy family is available. A fixed Fable 5 Judge is not independent from Sonnet 5 or another Anthropic worker. Selection should be policy-driven by worker family and verified health. If no independent healthy model exists, the result must disclose that limitation.

### Nuclear - REPLACE

**Current:** `anthropic/claude-opus-4.7`  
**Target:** `anthropic/claude-fable-5`  
**Cross-family alternate:** `openai/gpt-5.6-sol`  
**Optional lower-cost Anthropic alternate:** `anthropic/claude-opus-4.8`

Retire Opus 4.7 after qualifying 4.8. Fable 5 is already healthy and is the most defensible Anthropic model for the rare highest-difficulty seat. Sol provides a cross-family path and lower list price than Fable 5.

### Local - KEEP DISABLED

**Current:** ambiguous `qwen-local` label  
**Candidates for a separate hardware audit:** Qwen3 Coder Next, Qwen3 Coder 30B-A3B, GPT-OSS 20B

Do not map `qwen-local` to a model merely because weights exist. A valid local entry requires an exact model revision, quantization, memory requirement, context limit, launch command, adapter, health probe, and output-quality baseline. Kimi K3's 2.8T weights are not a practical single-Mac local target.

## Migration Risk

| Risk | Severity | Control |
|---|---|---|
| `deepseek-chat` retirement breaks scout and fallback execution | Critical | Qualify V4 Flash and migrate before 2026-07-24. |
| New model IDs pass configuration checks but fail at runtime | High | Require persisted probes with exact requested/selected/actual truth before eligibility. |
| Candidate quality is inferred from vendor benchmarks | High | Run the bounded FusionDesk seat evaluation suite and store evidence. |
| Judge and worker share a provider family | High | Enforce cross-family selection when a healthy alternative exists; disclose when unavailable. |
| Gemini 3.6 Flash and Kimi K3 have concentrated provider support | High | Canary only; monitor uptime, tool behavior, and fallback classification. |
| GPT-5.6 increases builder cost versus GPT-4o Mini | Medium | Keep GPT-4o Mini as utility; use Luna by default and Terra only on escalation. |
| New reasoning controls differ across model families | Medium | Add per-model parameter compatibility tests before registry promotion. |
| Existing 2K/4K output caps underuse 128K-capable models | Medium | Review limits separately using cost and mission safety policy; do not silently raise them. |
| Fallback-chain migration silently changes actual model | High | Update entries, aliases, seats, and fallback chain atomically with regression tests. |
| Undefined `strategist` route remains unreachable | High | Resolve the route/seat contract during the approved registry migration. |
| Stale cost distribution produces misleading planning | Medium | Replace hand-written names with exact profile IDs and measured usage after migration. |
| Local model setup exceeds available memory or lacks MLX support | High | Perform hardware/runtime audit before enabling any local candidate. |

## Final Recommended Registry

This is the target contract for implementation after approval. It is not applied to the repository.

### Production seats

| Seat | Primary | Alternate / escalation | Action |
|---|---|---|---|
| `scout` | `deepseek/deepseek-v4-flash` | `openai/gpt-4o-mini` utility fallback | Replace urgently |
| `researcher` | `google/gemini-2.5-flash` | `google/gemini-3.6-flash` canary only | Keep current, add canary |
| `builder` | `openai/gpt-5.6-luna` | `openai/gpt-5.6-terra` | Replace after qualification |
| `planner` | `anthropic/claude-sonnet-5` | `openai/gpt-5.6-terra` | Keep |
| `judge` | Healthy model from a different family than worker | Sol or Fable 5; Opus 4.8 lower-cost Anthropic alternate | Replace fixed-model policy |
| `nuclear` | `anthropic/claude-fable-5` | `openai/gpt-5.6-sol` | Replace Opus 4.7 |
| `local` | None | Exact Qwen or GPT-OSS candidate after hardware audit | Keep disabled |

### Registered utility and canary models

| Role | Model | Initial eligibility |
|---|---|---|
| Cheap utility | `openai/gpt-4o-mini` | Production only after existing health remains current |
| Builder escalation | `openai/gpt-5.6-terra` | Untested / ineligible |
| Independent Judge | `openai/gpt-5.6-sol` | Untested / ineligible |
| Research canary | `google/gemini-3.6-flash` | Experimental only |
| Long-horizon coding canary | `moonshotai/kimi-k3` | Experimental only |
| Anthropic alternate | `anthropic/claude-opus-4.8` | Untested / ineligible |
| Local candidate | Exact Qwen revision or GPT-OSS 20B | Offline / ineligible |

### Remove or deprecate after successful migration

- `deepseek/deepseek-chat`: remove after V4 Flash qualification because the provider is retiring it.
- `anthropic/claude-opus-4.7`: deprecate after Opus 4.8 qualification.
- `openai/gpt-4o`: remove from the default fallback chain after GPT-5.6 Terra is healthy.
- `gpt-4.1` and `gpt-4.1-mini` deprecated aliases: retain only if persisted missions still reference them, and always classify alias normalization explicitly.
- `qwen-local`: replace only when an exact local model contract exists; until then leave offline rather than inventing a mapping.

## Approval Gate and Migration Order

1. Approve the target lineup and spending envelope.
2. Immediately add and probe `deepseek/deepseek-v4-flash`; migrate scout before retirement.
3. Add GPT-5.6 Luna, Terra, and Sol as untested/ineligible entries.
4. Run seat-specific evaluations; promote only passing models.
5. Add Gemini 3.6 Flash and Kimi K3 as experimental canaries.
6. Add and probe Opus 4.8, then retire 4.7.
7. Implement cross-family Judge policy and update fallback ordering.
8. Reconcile profiles, `strategist`, costs, aliases, tests, and documentation in the same approved migration.
9. Run full registry validation, routing/dispatcher/Judge tests, all model probes, and the complete test suite.

## Sources

- [Anthropic model overview](https://docs.anthropic.com/en/docs/about-claude/models/overview)
- [Anthropic Sonnet 5 announcement](https://www.anthropic.com/news/claude-sonnet-5)
- [OpenRouter Claude Sonnet 5](https://openrouter.ai/anthropic/claude-sonnet-5)
- [OpenRouter Claude Fable 5 providers](https://openrouter.ai/anthropic/claude-fable-5/providers)
- [OpenRouter Claude Opus 4.8 providers](https://openrouter.ai/anthropic/claude-opus-4.8/providers)
- [OpenAI GPT-5.6 announcement and evaluations](https://openai.com/index/gpt-5-6/)
- [OpenRouter OpenAI model catalog](https://openrouter.ai/provider/openai)
- [Google Gemini model catalog](https://ai.google.dev/gemini-api/docs/models)
- [OpenRouter Gemini 3.6 Flash](https://openrouter.ai/google/gemini-3.6-flash)
- [DeepSeek V4 release and migration notice](https://api-docs.deepseek.com/news/news260424/)
- [OpenRouter DeepSeek V4 Flash providers](https://openrouter.ai/deepseek/deepseek-v4-flash/providers)
- [Kimi K3 technical blog](https://www.kimi.com/en/blog/kimi-k3)
- [OpenRouter Kimi K3](https://openrouter.ai/moonshotai/kimi-k3)
- [Qwen3-Coder release](https://qwenlm.github.io/blog/qwen3-coder/)
- [OpenAI GPT-OSS announcement](https://openai.com/index/introducing-gpt-oss/)

## Repository Impact

Only this report was created. No model registry, profile, seat, route, runtime, credential, or local-model configuration was changed.
