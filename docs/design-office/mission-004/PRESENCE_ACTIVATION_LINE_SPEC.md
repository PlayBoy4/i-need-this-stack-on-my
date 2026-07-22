# Fusion Presence Activation Line Specification

Status: approved concept for prototype specification

## Defining Idea

Presence is a thin, quiet signal line at the Executive Horizon. At rest it appears as a stable baseline waiting for evidence. It is not a microphone, recording indicator, waveform, ECG, oscilloscope, progress bar, or literal radar. It never implies that audio capture is active.

The line may change emphasis or reveal a short bounded segment when a real event occurs. Text beside it always names the state.

## State Contract

| Visible label | Runtime source | Line behavior | Required text |
| --- | --- | --- | --- |
| Ready | Current health plus canonical command availability | Thin neutral baseline | Ready for executive intent |
| Receiving | `command.received` | One bounded segment becomes visible | Command received |
| Understanding | Router interpretation or planning event | Segment shifts once to the interpreted-intent anchor | Understanding the requested outcome |
| Working | Research, capability, RuntimeDispatcher, or verification event | Active segment advances only when a new event arrives | Current phase and owning mission |
| Waiting | Persisted approval, dependency, or blocker | Segment stops at a clear break | Exact decision or dependency required |
| Responding | Verified Executive response event | Segment resolves to a complete keyline | Verified result ready |
| Failed | Persisted failure evidence | Broken keyline with failure text | Failure reason and safe next action |
| Disconnected | Current failed health observation | Muted interrupted keyline | What is unavailable and what remains usable |

## Motion Rules

- No continuous sweep, scan, pulse, traveling glow, or autonomous waveform.
- A new persisted event may cause one transition of 120-180ms using motion tokens.
- Multiple events update the segment position discretely; elapsed time never moves it.
- Reduced motion makes every update immediate.
- Background mission events do not animate the selected mission line unless they create a global interruption.

## Visual Rules

- Use neutral and existing semantic tokens; do not use green as an ambient monitor color.
- Verified, approval, and failure colors appear only with their textual state.
- The line remains one-dimensional and subordinate to mission content.
- No circular housing, orbit, sweep arc, dot cloud, equalizer bars, or decorative noise.
- The active segment does not encode percentage completion.

## Interaction

- The line itself is not a button.
- The adjacent state label may open Presence evidence history through a labeled disclosure.
- Evidence history exposes event type, timestamp, mission/step ID, source owner, severity, and evidence reference.
- Ordinary state changes never move focus.

## Accessibility

- The drawn line is `aria-hidden="true"`.
- Adjacent state text uses a restrained `role="status"` only for meaningful changes.
- Approval and failure follow their own alert rules.
- State is understandable with CSS, animation, and color removed.
- Repeated identical state announcements are suppressed.

## Responsive Behavior

- **Desktop:** horizontal line occupies the right Executive Horizon or top boundary of contextual work.
- **Laptop:** line shortens and state text remains visible; event history defaults closed.
- **Tablet:** line and label become a compact header row.
- **Phone:** line appears after mission identity and before material interruption; no persistent side rail.
- **200% zoom:** line may shorten but state text cannot be removed.

## Evidence Required Before Approval

- Real-event fixtures for every state.
- BrowserRuntime screenshots for desktop, laptop, tablet, phone, zoom, and reduced motion.
- AX evidence showing the line hidden and state text present.
- Proof that no CSS timer or animation advances state.
- Presence Engine event IDs for every non-ready state.
