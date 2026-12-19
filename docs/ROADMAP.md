# MATE roadmap — make the twin dependable before making it autonomous

A convincing “another me” is a measured system, not an unlimited agent loop. Each phase should ship only after it has tests, clear permissions, an undo path where possible, and a user-visible activity log.

## Phase 0 — useful local core (in this repository)

- Ollama + bounded tool-use loop; personal SQLite memory; local web app and CLI.
- Workspace-only file tools; approval for shell and writes; six tool steps maximum.
- GitHub read-only tool and public-web search/fetch.
- Initial push-to-talk voice path is now wired as an optional local Whisper input plus browser speech output. No wake word, always-listening mode, voice clone, or meeting attendance.

## Phase 1 — dependable daily assistant

- Add a task/activity ledger, durable approvals, cancellation, tool timeouts, retries with budgets, and structured audit records.
- Add evaluation fixtures for tool selection, memory retrieval, prompt injection, refusal, recovery from errors, and latency on this exact laptop.
- Add encrypted-at-rest memory option, export/delete controls, retention settings, and user-editable identity/preferences.
- Validate push-to-talk transcription quality, language handling, and end-to-end voice latency on Rao's laptop; add local TTS only after verifying an appropriate offline voice. Wake word stays off until the user explicitly enables it and can see/mute microphone status.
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
