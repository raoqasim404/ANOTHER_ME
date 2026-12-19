# MATE roadmap — make the twin dependable before making it autonomous

A convincing “another me” is a measured system, not an unlimited agent loop. Each phase should ship only after it has tests, clear permissions, an undo path where possible, and a user-visible activity log.

## Phase 0 — useful local core (in this repository)

- Ollama + bounded tool-use loop; personal SQLite memory; local web app and CLI. On startup, save the owner's explicit MATE project vision and iteration preference once in local memory, so MATE can recall these without pretending it knows unrelated biography.
- Workspace-only file tools; approval for shell and writes; six tool steps maximum.
- GitHub read-only tool and public-web search/fetch.
- Initial push-to-talk voice path is now wired as an optional local Whisper input plus browser speech output. No wake word, always-listening mode, voice clone, or meeting attendance.

## Phase 1 — dependable daily assistant

- **First activity-ledger increment (this branch):** persist per-conversation tool start/completion/failure and approval requested/approved/rejected/expired events. The log intentionally excludes prompts, tool arguments, and results. Approval tokens are single-use, expire after ten minutes, and are not revived after a restart. Remaining: task-level status, cancellation, safe tool timeouts/retry budgets, and export/retention controls for activity.
- Add evaluation fixtures for tool selection, memory retrieval, prompt injection, refusal, recovery from errors, and latency on this exact laptop.
- Add encrypted-at-rest memory option, export/delete controls, retention settings, and user-editable identity/preferences.
- Voice iteration (this branch): use the multilingual `small` Whisper model by default for recognition quality, allow a `base` speed trade-off, choose Auto/English/Hindi/Urdu/Punjabi hints, enable browser noise suppression/automatic gain control, avoid the aggressive VAD gate that can drop quiet speech, and let Rao select installed reply voices and speech speed. Tray voice requests use the configured fast Ollama model when installed, a shorter history/context, and concise replies. The small model downloads separately on first use and may take longer on CPU; this remains push-to-talk, not always listening. Measure real response times on Rao's laptop before setting a speed claim.
- Windows companion first step (this branch): optional system-tray app starts/manages the local server without leaving a terminal open, provides a visible recording state and global Ctrl+Alt+M push-to-talk, uses local transcription and Windows speech output, and asks through a native dialog before consequential tool calls. It only stops a server it owns. Remaining work: better recovery/notifications, user-login startup opt-in, configurable voice/device/language controls, and deeper integration with the desktop. No wake word or always-listening microphone yet.
- Add local wake-word detection only after the companion has a visible listening indicator, one-click hardware/software mute, configurable quiet hours, and a tested false-wake rate. The wake detector should not upload audio.
- Desktop-control first step (this branch): approval-gated Windows UI Automation can inspect named visible windows, launch Notepad/Calculator/Explorer/Edge, click a unique named control, and set text only in non-password Edit fields. Remaining: app-specific multi-step plans, live activity/undo, recovery when a UI changes, and visual inspection. No guessed coordinates, broad keyboard macros, or password entry.
- Validate voice quality and end-to-end latency on Rao's laptop. Whisper cannot reliably recover speech that is too quiet, far from the microphone, or masked by noise; measure Urdu and routine-volume speech separately before claiming success.
- Build a resource-aware model router: smaller model for quick intents, larger local model for reasoning, optional disclosed cloud escalation only after confirmation. Measure RAM and tokens/sec before recommending defaults.

## Phase 2 — carefully scoped connectors

Integrate one connector at a time with official OAuth/API paths and minimum scopes. Start read-only, show exactly which account is connected, support revoke/disconnect, and test against mocks before real calls.

1. Calendar and Gmail/Drive read/search; explicit confirmation before creating or sending.
2. GitHub issues/PRs, then branch/commit actions with previews and confirmation.
3. Dropbox, Linear, Supabase, and Vercel based on Rao's actual projects and permissions.
4. Social channels only through official APIs; no session-cookie scraping or platform-policy evasion.

Never put OAuth tokens into prompts, logs, memory, source code, or client-visible responses. Store secrets in the OS credential manager, rotate/revoke easily, and separate read from write scopes.

## Phase 3 — reachability and voice

- Phone access should use a private authenticated channel (for example, a device-paired app or secured self-hosted gateway), not a public unauthenticated FastAPI port.
- Wake word + VAD + interruptible speech pipeline; visible mute control and no audio retention by default.
- A “same voice” option requires the user's informed enrollment and explicit controls. It must not mislead meeting participants. Add clear AI disclosure and a hard user-approval policy for speaking in another person's name.
- For remote use, prefer a small always-on host or a managed service with explicit data boundaries over keeping a laptop awake indefinitely.

## Phase 4 — limited autonomy, never self-modifying without review

- User-defined goals, schedules, budgets, quiet hours, and bounded task queues.
- Proactive suggestions and drafts first. Sending, posting, applying, purchasing, changing access, or contacting people stays approval-gated.
- “Self-improvement” means proposing a tested change, comparing it against a stable evaluation set, explaining the diff, and asking Rao to approve it. Never let the agent silently rewrite its own safety rules, install arbitrary code, or expand permissions.
- Add backups, restore drills, health checks, cost/resource ceilings, crash recovery, and explicit pause/kill switches.

## Success criteria to define with Rao

- P50/P95 first-response latency on the ProBook, by model and task type.
- Tool success rate and recovery rate on a curated benchmark of real tasks.
- Memory precision: useful facts recalled, stale facts corrected, and sensitive facts excluded.
- Zero unapproved external side effects in adversarial and regression tests.
- Voice false-wake rate, transcription quality in Rao's languages/room, and response time.
- Clear monthly cost and privacy trade-off if optional cloud models are enabled.
