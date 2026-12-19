# MATE: personal-agent vision and build contract

## The ambition

MATE is intended to grow into Rao's local-first personal agent: a voice-capable, context-aware system that can help with work across the computer and internet, remember information Rao chooses to keep, and be reachable from the laptop and—later—the phone. “Another me” is the north star, not a claim that a model is Rao, human-level, omniscient, or already autonomous.

The goal is not an assistant that merely sounds confident. Progress means reliable, measurable capabilities: understand the request, make a plan, use the right tool, show the action, ask when risk requires it, recover from errors, and report what actually happened.

## Capability contract

- **Local first:** keep private memory, transcription, and the default model on devices Rao controls where practical. Clearly label every feature that sends a query or content to an external service.
- **Voice in and out:** support English, Urdu, Hindi, and Punjabi as real language paths; provide push-to-talk first. Wake-word listening is a later, explicit opt-in with visible microphone state and a hard mute.
- **Useful work:** expand from chat into scoped computer and account tasks, with a visible plan, progress, evidence, and an approval/undo boundary for consequential actions.
- **Personalization:** remember only information Rao deliberately shares or approves. Show what was saved, allow edit/delete/export, and distinguish user profile from this chat's temporary context.
- **Internet knowledge:** retrieve current information with source evidence; never imply that one model permanently contains all internet knowledge.
- **Continuous improvement:** propose code/config changes, run evaluations, expose the diff and results, and require owner approval. No silent self-modification, permission expansion, or arbitrary background actions.
- **Honest identity:** do not impersonate Rao. Any future meeting or communication feature must disclose AI participation and get explicit review before speaking or sending in Rao's name.

## Staged implementation

1. **Dependable personal core — current:** local chat/model, explicit SQLite memory, bounded tools and approvals, push-to-talk speech, multilingual selection, selectable system TTS. Close gaps in speed, memory relevance, voice recognition, Windows runtime stability, cancellation, and activity records.
2. **Windows companion:** first steps shipped on the current branch: optional tray app manages a hidden local server, opens the UI on demand, and offers global Ctrl+Alt+M push-to-talk with a visible recording state, local transcription, Windows speech output, and native action approvals. Still needed: user-session startup opt-in, better recovery, configurable voice/device controls, and a microphone kill/mute switch. Then evaluate a local wake detector with measured false activations before enabling it.
3. **Visible desktop operator:** first UI Automation milestone shipped on the current branch: approved visible-window/control inspection, an allowlist to launch Notepad/Calculator/Explorer/Edge, and exact-name/AutomationId click or non-password Edit actions. Remaining: robust app-specific workflows, action history/undo, and broader visual inspection. Keep approvals bound to the request and exact action; never allow guessed coordinates or unapproved sends/deletes/account changes.
4. **Personal work connectors:** one service at a time, official APIs/OAuth and least privilege. Start read-only; draft first; gate sending/publishing. Keep credentials in the OS credential store, out of prompts and logs.
5. **Phone reachability:** pair a phone with an authenticated private gateway. Never expose the current unauthenticated local API to the public internet.
6. **Meetings and proactive work:** only after voice reliability, identity disclosure, consent, retention controls, and review policies are implemented. Voice likeness requires explicit enrollment and is never used to deceive.
7. **Evidence-based adaptation:** collect opt-in quality feedback, run a regression/evaluation suite, compare model and tool changes on Rao's actual laptop, and show results before enabling changes.

## Definition of “next level”

A release is an improvement only when a user-visible task works more reliably, faster, or with less friction, and regression tests prove safety boundaries still hold. Track voice word-error rate by language/noise/volume; response P50/P95 latency; tool success/recovery rates; false wake-ups; and unapproved side effects. Do not market a capability based on a roadmap item.
