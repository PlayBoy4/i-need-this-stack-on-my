# FusionDesk Voice Runtime Contract

Status: provider-neutral behavioral contract; voice runtime not implemented by this document

## Purpose

Make voice a first-class input and output layer for the existing Executive command path. Voice never creates a second assistant, chat store, mission runtime, approval path, or source of truth.

VoxCPM2 is the proposed initial voice-rendering backend behind a provider-neutral renderer interface. Its installation, reachability, model identity, license, latency, and audio quality remain unverified until implemented and tested.

## Voice Runtime Boundaries

Proposed interfaces:

| Interface | Responsibility | Forbidden responsibility |
| --- | --- | --- |
| `VoiceCaptureProvider` | Microphone permission, capture start/stop, input device evidence | Intent interpretation or approval |
| `SpeechRecognitionProvider` | Audio-to-interim and confirmed transcript with confidence and timestamps | Mission creation before transcript confirmation policy |
| `VoiceSessionCoordinator` | State, barge-in, transcript synchronization, routing confirmed commands | Tool or model execution |
| `VoiceRenderer` | Verified text-to-audio rendering and renderer proof | Rewriting response meaning |
| `AudioRouteProvider` | Output device selection, playback, interruption, route changes | Deciding what Fusion says |

All confirmed commands enter the Executive Command Contract with source `voice`.

## Push-To-Talk

Push-to-talk is the default voice mode for initial implementation.

- User explicitly starts capture.
- Visual state and optional earcon confirm capture only after microphone start evidence.
- Releasing or selecting stop ends capture and begins transcript finalization.
- Confirmed transcript is visible before or when routed according to command risk policy.
- Cancel discards unsent capture but preserves minimal operational audit without semantic memory.
- No ambient listening occurs outside the active capture window.

## Optional Hands-Free Mode

Hands-free is opt-in per device/session, visibly indicated, quickly disabled, and subordinate to microphone and privacy policy. It requires a verified wake detector and cannot be simulated by always-on transcription. Sensitive environments may prohibit it.

## Wake Behavior

- Wake phrase is configurable but must identify Fusion without imitating a person.
- Wake event opens a bounded listening window.
- False wake can be cancelled without creating a command.
- Repeated wake while speaking invokes barge-in policy, not a second session.
- Wake detection evidence includes provider, device, time, confidence, and session ID.
- No wake animation appears without an actual detector event.

## Voice State Contract

| State | Required runtime evidence | Visible/caption behavior | Spoken behavior |
| --- | --- | --- | --- |
| idle | No active capture/playback plus current route status | Microphone availability and mode | Silent |
| listening | Capture-start event and input route | Persistent listening label and stop/cancel | Optional short earcon, no filler speech |
| understanding | Confirmed transcript submitted to Executive Router | Confirmed transcript and interpreted goal | Concise confirmation only when useful |
| planning | Planner event or plan record | Plan state and objective | Silent unless requested or clarification needed |
| working | Runtime event | Active mission and phase | Silent by default |
| waiting | Persisted dependency or approval | Reason, owning mission, action | Speak only approval/blocker that needs Gerald |
| speaking | Renderer-start and audio-route events | Synchronized captions and stop action | Render verified response only |
| interrupted | Barge-in, route loss, user stop, or system interruption | Interrupted label and recoverable transcript | Stop promptly |
| recovering | Durable session/mission state plus recovery event | What was preserved and next action | Brief only if action is required |
| offline | Current provider/route failure | Affected capability, fallback, timestamp | Use verified fallback renderer or remain silent |

## Listening And Transcript Synchronization

- Interim transcript is visibly labeled interim and never routed as final unless an explicit streaming-command policy is later approved.
- Confirmed transcript preserves exact recognized text, timestamps, language, recognition provider, and confidence.
- User corrections create a new transcript version linked to the original; they do not rewrite audit evidence.
- Visual transcript, command raw input, captions, and spoken response reference the same voice session and command IDs.
- Precision-critical code, paths, prompts, contracts, manifests, secrets, amounts, and identifiers require exact visual confirmation or non-voice transfer.

## Barge-In And Interruption

- Barge-in stops renderer playback immediately when the audio runtime confirms stop.
- Captured barge-in becomes a new utterance in the same voice session.
- "Stop speaking" stops audio only.
- "Cancel mission" enters the Executive command and mission cancellation policy; it is not an audio control shortcut.
- Ambiguous interruption does not approve, cancel, publish, purchase, deploy, or delete.
- High-risk approval responses require explicit recognized intent and may require visual confirmation or authenticated input.

## Speaking Contract

Fusion speaks to advance the mission. Spoken responses prioritize:

1. requested clarification;
2. consequential approval;
3. material blocker or failure;
4. concise verified result;
5. next action when useful.

Fusion does not narrate every phase, read raw evidence by default, fill silence, expose chain-of-thought, or announce unverified completion.

## Fusion Voice Character

- calm, mature, warm, concise, deliberate, confident, restrained;
- never impersonates or imitates a real person;
- neutral about uncertainty: names it without theatrical hesitation;
- uses short sentences and concrete actions;
- distinguishes recommendation from execution and verification;
- avoids praise, filler, urgency theater, and synthetic emotion.

## Voice Modes

| Mode | Output contract |
| --- | --- |
| concise | One outcome, critical evidence status, and next action |
| detailed | Structured spoken summary with optional evidence sections on request |
| approval | Action, consequence, cost/risk, and explicit choices |
| silent | Captions and visual state only |

Mode changes are user preferences stored with scope and provenance, not inferred permanently from one interaction.

## Microphone Permissions

- Permission request explains purpose and capture mode before OS prompt.
- Denial leaves typing fully functional.
- Revocation moves voice to offline/degraded state without affecting mission truth.
- Permission state is observed, timestamped, and never assumed.
- The UI always shows when capture is active.

## Audio Routing

- Input and output devices are named when available.
- Route changes during capture or playback generate events.
- Private output policy can prohibit speakers for sensitive responses.
- Headphone removal or route loss pauses/stops sensitive playback according to policy.
- Audio routing never changes response content or authorization.

## Privacy

- Store the minimum audio required by explicit retention policy.
- Default semantic memory uses confirmed text and verified outcomes, not raw voice biometrics.
- Raw audio is not Flint semantic memory.
- Provider transmission, retention, locale, and privacy class are disclosed.
- Secrets and sensitive data are redacted from logs and captions where policy requires.
- Hands-free mode has an unmistakable active indicator and session stop.

## VoxCPM2 Renderer Abstraction

The proposed adapter implements `VoiceRenderer` and returns:

- renderer ID and version;
- requested voice profile and actual profile;
- input text hash and language;
- audio format, duration, and output reference;
- synthesis start/end times and latency;
- local/remote and privacy classification;
- fallback used and reason;
- error and recovery evidence.

VoxCPM2-specific configuration remains behind the adapter. Executive, Mission Runtime, Presence, and UI consume only the provider-neutral result.

## Fallback Renderer Behavior

Fallback order is explicit policy, not silent substitution:

1. retry VoxCPM2 only for classified transient errors within budget;
2. use another configured renderer with compatible privacy and voice policy;
3. use OS speech only if explicitly approved and identified;
4. fall back to captions/text and remain silent.

Every fallback reports requested renderer, selected renderer, actual renderer, fallback status, and reason. A fallback may not imitate the VoxCPM2 voice or a real person.

## Provisional Latency Goals

These are design targets, not current capability claims:

- capture indicator after confirmed start: <= 250 ms;
- interim caption after recognizer segment: <= 400 ms;
- final transcript after capture end: <= 900 ms for ordinary utterances;
- command receipt acknowledgment after final transcript: <= 500 ms;
- first rendered audio after verified concise response: <= 1,500 ms;
- barge-in playback stop after detected interruption: <= 250 ms.

Measurement must separate device, recognition, Executive, verification, synthesis, and playback latency.

## Runtime Evidence For Spoken Status

Every spoken phrase records:

- voice session and utterance IDs;
- command/mission ID if applicable;
- triggering event and evidence reference;
- response text and verification state;
- renderer requested, selected, and actual;
- fallback and reason;
- audio route and playback status;
- caption synchronization reference;
- interruption or completion event.

Without this evidence, Fusion may display verified text but must not claim voice delivery succeeded.
