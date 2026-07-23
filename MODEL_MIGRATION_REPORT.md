# FusionDesk Model Migration Report

**Migration date:** 2026-07-23  
**Recommendation:** READY WITH MINOR ISSUES

## Executive Summary

FusionDesk now has a registry-driven, health-qualified model lineup with eight production-eligible remote models, two experimental-only canaries, one unavailable remote model, and one disabled local placeholder. Missions validate every assigned worker and Judge model before the first runtime step. The default Builder is GPT-5.6 Luna, the Planner remains Claude Sonnet 5, and Judge selection uses a healthy provider family independent from the worker whenever one is available.

A privacy-safe provider-backed document mission completed through the canonical Executive path. It performed public research, generated four files with GPT-5.6 Luna, read and verified every file, used Claude Opus 4.8 as an independent Judge, persisted Flint evidence, and completed with zero failures.

## Original Failure

The failed mission was persisted as:

- Executive record: `flint/memory/executive/20260723-015509-exec-0acb4cb93847.json`
- Mission record: `flint/memory/missions/create-and-organize-a-job-applicatio-f0408602.json`
- Mission ID: `create-and-organize-a-job-applicatio-f0408602`
- Final error: `Model is not active in registry: anthropic/claude-fable-5`

The error text was misleading. The mission requested internal seat `claude-sonnet`, but Sonnet was skipped as ineligible. The engine then attempted every global fallback. Each connector call repeated model eligibility resolution without preserving the experimental override used to build the candidate list. All candidates failed locally with `inactive_model`; Fable was only the last candidate, so its error replaced the earlier failures.

The mission also began research before discovering the invalid model plan, and RuntimeDispatcher discarded the failed execution attempt list when it raised the final error.

## Root Cause

1. Model eligibility was checked twice with different execution context.
2. There was no mission-level preflight before RuntimeDispatcher began work.
3. Failure projection preserved only the final fallback error.
4. The fallback chain included retired, superseded, or unavailable entries.
5. The document objective compiled to research and model output but did not require real artifact creation.

## Invalid References Found

| Reference | Finding | Resolution |
|---|---|---|
| `deepseek/deepseek-chat` | DeepSeek scheduled retirement for 2026-07-24. | Replaced by `deepseek/deepseek-v4-flash`; old names are explicit deprecated aliases only. |
| `openai/gpt-4o` | Superseded in the approved lineup. | Removed from execution registry and fallback chain. |
| `gpt-4.1`, `gpt-4.1-mini` compatibility aliases | Names did not truthfully identify the mapped GPT-4o models. | Removed; they no longer resolve silently. |
| `anthropic/claude-opus-4.7` | Superseded by Opus 4.8. | Retired only after Opus 4.8 passed a live probe. |
| `anthropic/claude-fable-5` | Identifier exists, but the official OpenRouter page listed no serving provider on 2026-07-23. | Retained for truth/history with `offline` state; removed from seats and fallback. |
| `qwen-local` | No exact model revision, adapter, endpoint, or runtime proof. | Remains offline and ineligible. |
| `strategist` route seat | Route referenced an undefined seat. | Replaced with the existing `researcher` seat. |
| Old cost-policy keys | Did not map to executable profile IDs. | Reconciled to current profile IDs. |

## Registry Changes

### Production-eligible

1. `anthropic/claude-sonnet-5`
2. `openai/gpt-4o-mini`
3. `google/gemini-2.5-flash`
4. `deepseek/deepseek-v4-flash`
5. `openai/gpt-5.6-luna`
6. `openai/gpt-5.6-terra`
7. `openai/gpt-5.6-sol`
8. `anthropic/claude-opus-4.8`

### Experimental-only

- `google/gemini-3.6-flash`
- `moonshotai/kimi-k3`

Both canaries passed minimal health probes, but `experimental_only: true` prevents production seating without an explicit override.

### Ineligible

- `anthropic/claude-fable-5`: offline
- `qwen-local`: offline

The execution registry contains 12 entries. The profile catalog contains 15 profiles; unconfigured/profile-only entries remain non-executable.

## Seat Changes

| Seat | Assignment | Policy |
|---|---|---|
| Scout | `deepseek-v4-flash` | Cheap discovery and repository scanning |
| Researcher | `gemini-2.5-flash` | Qualified long-context research baseline |
| Builder | `gpt-5.6-luna` | Primary implementation and document generation |
| Planner | `claude-sonnet` | Retained approved planner |
| Judge | `gpt-5.6-sol` | Default candidate; runtime switches provider family when worker is OpenAI |
| Nuclear | `claude-opus-4.8` | Qualified premium escalation |
| Local | `qwen-local` | Disabled |

Builder escalation preference is GPT-5.6 Terra. GPT-4o Mini remains registered for inexpensive utility work.

Judge independence compares canonical provider families, not only exact model IDs. In the live proof, the OpenAI Luna worker caused the Judge policy to select Anthropic Opus 4.8 instead of OpenAI Sol. If no healthy independent family exists, the plan explicitly records that limitation.

## Provider Verification Sources

- DeepSeek retirement and V4 identifiers: https://api-docs.deepseek.com/updates/
- DeepSeek V4 Flash OpenRouter identifier: https://openrouter.ai/deepseek/deepseek-v4-flash
- GPT-5.6 Luna: https://openrouter.ai/openai/gpt-5.6-luna
- GPT-5.6 Terra: https://openrouter.ai/openai/gpt-5.6-terra
- GPT-5.6 Sol: https://openrouter.ai/openai/gpt-5.6-sol
- Claude Sonnet 5: https://openrouter.ai/anthropic/claude-sonnet-5
- Claude Opus 4.8: https://openrouter.ai/anthropic/claude-opus-4.8
- Claude Fable 5 availability: https://openrouter.ai/anthropic/claude-fable-5
- Gemini 2.5 Flash: https://openrouter.ai/google/gemini-2.5-flash
- Gemini 3.6 Flash: https://openrouter.ai/google/gemini-3.6-flash
- Kimi K3: https://openrouter.ai/moonshotai/kimi-k3

No identifier was inferred from a marketing name. Every registered remote provider ID has a provider/gateway documentation URL.

## Preflight Validation

`validate_model_plan` evaluates explicit seat assignments against one persisted health snapshot. It records:

- internal requested model
- canonical provider model
- seat
- configuration state
- health state
- eligibility
- exact failure code and message

Missing assignments fail with `MODEL_ASSIGNMENT_MISSING`. Unknown IDs fail with `MODEL_NOT_REGISTERED`. Unhealthy, offline, unconfigured, or policy-blocked assignments fail with `MODEL_NOT_ELIGIBLE`.

Mission Runtime runs worker and Judge preflight before transitioning to `EXECUTING`. A failed preflight persists `MODEL_PREFLIGHT_FAILED`, invokes no model, executes no capability, and records deterministic verification evidence.

RuntimeDispatcher now preserves failed execution/model-truth proof instead of replacing the attempt list with only the last exception.

## Test Results

Final validation:

- Focused model/seat/mission suite: 38 passed
- Bounded document and model execution suite: 43 passed
- Executive/model regression subset: 76 passed
- Event-stream regression: 6 passed
- Full suite: **391 passed in 16.35 seconds**
- Registry validator: **68 skills, 15 connectors, 15 model profiles**
- Python compilation: passed for `dashboard`, `fusiondesk`, `scripts`, and `tests`
- JavaScript validation: not required; no JavaScript changed
- Shell syntax validation: not required; no shell scripts changed
- `git diff --check`: passed

Regression coverage includes:

- inactive and absent assignments blocked before dispatch
- exact model/profile reconciliation
- truthful GPT identifiers
- canary production exclusion
- live-health eligibility
- offline local models
- modern seat assignment
- cross-family Judge selection
- Judge fallback excluding the model that actually failed or refused
- verified four-artifact document workflow compilation

## Provider Health Results

All probes used the existing minimal four-token health request and recorded requested, selected, actual, provider, latency, timestamp, and failure reason.

| Model | Result | Actual model | Latency |
|---|---|---|---:|
| Claude Sonnet 5 | Healthy | `anthropic/claude-sonnet-5` | 6,505 ms |
| GPT-4o Mini | Healthy | `openai/gpt-4o-mini` | 1,232 ms |
| Gemini 2.5 Flash | Healthy | `google/gemini-2.5-flash` | 660 ms |
| DeepSeek V4 Flash | Healthy | `deepseek/deepseek-v4-flash` | 1,875 ms |
| GPT-5.6 Luna | Healthy | `openai/gpt-5.6-luna` | 725 ms |
| GPT-5.6 Terra | Healthy | `openai/gpt-5.6-terra` | 1,087 ms |
| GPT-5.6 Sol | Healthy | `openai/gpt-5.6-sol` | 2,198 ms |
| Claude Opus 4.8 | Healthy | `anthropic/claude-opus-4.8` | 1,752 ms |
| Gemini 3.6 Flash | Healthy, experimental-only | `google/gemini-3.6-flash` | 5,697 ms |
| Kimi K3 | Healthy, experimental-only | `moonshotai/kimi-k3` | 6,496 ms |

The first sandboxed Luna attempt failed DNS and recorded `unreachable`; the approved network retry succeeded and replaced it with a healthy record. Credentials were not printed or persisted in evidence.

## End-to-End Mission Evidence

The original stored objective contains private job-application data. Exporting it to public research and model providers was blocked. The proof therefore used the same functional workflow with an unnamed candidate and mandatory `[USER INPUT REQUIRED]` placeholders.

- Command ID: `exec-d9db9d8b720a`
- Mission ID: `research-current-legitimate-remote-h-69238119`
- Command status: complete
- Mission state: COMPLETED
- Mission verification: VERIFIED
- Model preflight: passed
- Runtime steps: 15
- Every runtime step verified: yes
- Public research provider: `openrouter_web_search`
- Research sources: 2
- Worker requested: `gpt-5.6-luna`
- Worker selected/actual: `openai/gpt-5.6-luna`
- Worker calls: 4
- Worker fallback: false
- Judge requested: `gpt-5.6-sol`
- Judge selected/actual: `anthropic/claude-opus-4.8`
- Judge substitution: cross-family policy restriction
- Judge fallback: false
- Failures: 0
- Flint mission record: `flint/memory/missions/research-current-legitimate-remote-h-69238119.json`
- Flint verification record: `flint/memory/document_generation/research-current-legitimate-remote-h-69238119.json`

## Files Generated

All generated files were created by RuntimeDispatcher, read back, checksummed, and verified.

| File | Bytes | SHA-256 |
|---|---:|---|
| `dashboard/runtime/generated-documents/research-current-legitimate-remote-h-69238119/resume.md` | 4,829 | `2fd57aa743a72009b18bc3eadd88dd5c4e93fa57a764d17f4a271383312dc530` |
| `dashboard/runtime/generated-documents/research-current-legitimate-remote-h-69238119/professional-profile.md` | 5,694 | `073dd8cb3622b6cacdff072634e4cfe63803eeba6d3edb1c2d48e57df14dd62f` |
| `dashboard/runtime/generated-documents/research-current-legitimate-remote-h-69238119/cover-letter.md` | 2,229 | `871cbf6dcfce0089a50763856ac6d4f81103de0d54c76ac57d15d7af21c5197d` |
| `dashboard/runtime/generated-documents/research-current-legitimate-remote-h-69238119/application-tracker.csv` | 544 | `a296bf84a152616d387a7c12bc35d70d90cad14786cd7e1b6392e53dd56b0e58` |

The CSV parsed as 3 rows and 9 columns. No application was submitted.

## Remaining Issues

1. The original private candidate data was not sent to external providers. Human review and explicit informed approval are required before using personal data in a live provider-backed run.
2. Fable 5 remains offline until OpenRouter exposes a serving provider.
3. Gemini 3.6 Flash and Kimi K3 are new, single-provider canaries. A health probe does not qualify them for production quality.
4. Qwen Local still lacks an exact model, adapter, endpoint, and hardware/runtime proof.
5. The live research returned two sources with undated freshness metadata. Generated documents are templates and require human fact completion.
6. The bounded document runtime currently creates Markdown and CSV, not PDF or DOCX.
7. The unrelated event-stream heartbeat test exposed a scheduler-bound deadline bug; the stream now guarantees one nonterminal metadata heartbeat before its final snapshot.

## Git Status

Expected final worktree exception:

- `phone/claude-screen-to-phone` remains modified from pre-existing user work and was not touched or staged.

Generated dashboard artifacts and Flint document evidence remain on disk and are ignored as runtime output. No push was performed.

## Release Recommendation

**READY WITH MINOR ISSUES**

The production model lineup, preflight enforcement, cross-family Judge policy, registry validation, tests, and provider-backed document proof are operational. Remaining issues are external availability, canary maturity, local-runtime absence, and human completion/approval for private job-application data.
