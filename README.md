# MATE — Another Me

**MATE is a local-first assistant prototype.** Its Python agent, Windows desktop app, and speech path have not met Rao's reliability expectations on his laptop. Do not treat the MATE UI/voice implementation as a dependable daily assistant yet.

> **Recommended experiment now:** use [OpenJarvis](https://github.com/open-jarvis/OpenJarvis) as the local-first assistant candidate, with [Ollama](https://ollama.com/) and optional [Freefall](https://github.com/walidboulanouar/freefall) desktop tools over MCP. OpenClaw remains an alternative if messaging channels and its broader gateway matter more. Do not run multiple agent runtimes as co-equal “brains” until one is tested end-to-end. See [docs/OPENCLAW-FREEFALL.md](docs/OPENCLAW-FREEFALL.md) for the comparison and setup. Windows voice/control still requires testing on Rao's machine.

> MATE is a foundation, not a finished autonomous human replacement. It does not currently read or send WhatsApp messages, attend meetings, manage social accounts, or clone your voice. Those require carefully scoped integrations, identity safeguards, and explicit consent. The roadmap calls them out rather than pretending they already work. The long-term product direction and build contract are in [docs/VISION.md](docs/VISION.md); this vision is stored as local project memory on startup so MATE can accurately recall why it is being built.

## MATE prototype capabilities (not Windows reliability claims)

- **Local-first brain:** defaults to Ollama on your machine. Optionally, set `MATE_BRAIN_BACKEND=openjarvis` to route MATE's chat/tool-call inference through OpenJarvis's loopback OpenAI-compatible API; MATE still owns its current memory, tools, and approval decisions. No cloud key is required for either local route. Model quality and speed depend on the model/hardware.
- **Private local web app:** a responsive chat UI at `http://127.0.0.1:8000` with per-browser conversation history and streamed assistant tokens.
- **Bounded agent loop:** tool calling with a six-step ceiling, errors returned to the model, and no unrestricted autonomous loop.
- **Persistent memory:** SQLite facts and conversation history with local full-text search. MATE seeds the owner-approved project vision once on startup so it can state this project goal accurately; it does not invent personal biography. You can inspect memory from the UI.
- **Starter tools:** web search/fetch, browser page text extraction, workspace file read/list/write, machine info, GitHub read operations, and explicit memory store/recall. With the Windows desktop extra, MATE can inspect named UI Automation controls, launch four allowlisted apps, click uniquely matched controls, and set text in non-password Edit fields only by exact AutomationId. Visible-window inspection and allowlisted app launches are low-risk and do not prompt again; UI clicks/text entry remain approved.
- **Reviewable activity:** tool starts/completions/failures and approval outcomes are recorded locally per conversation. The activity view stores only event type and tool name—not prompts, arguments, or results. Pending approvals expire after 10 minutes, are single-use, and are not restored after a server restart.
- **Approval before execution:** shell commands and file writes pause for your approval. The approval screen shows the exact arguments and expiry; rejecting or letting the approval expire means the action does not run.
- **Local-only by default:** server binds to loopback. Do not expose it to your LAN or the internet without adding authentication and transport security.

## Your laptop and model choice

The screenshot shows an HP ProBook 450 G8 with an 11th-gen i7-1165G7, 16 GB RAM, Intel Iris Xe integrated graphics, and Windows 11 Pro. This is a good machine for a useful **CPU-first** assistant, but it is not a workstation GPU. It cannot run a frontier-scale model locally, and generation speed will vary with quantization, context, thermals, and what else Windows is doing.

Start with `qwen3:8b` (the better-quality lane) and an **8K context**. If it feels too slow or memory pressure rises, use `qwen3:4b` and/or lower `MATE_NUM_CTX` to `4096`. The 4B model will usually respond faster; the 8B model should be given more time for reasoning. A hosted model can optionally be added later as an explicit escalation path, but that trades privacy for capability and may incur cost. Local models are not “100x smarter”; a digital twin becomes useful through reliable tools, grounded memory, careful evaluation, and your feedback—not by claiming superhuman intelligence.

## Quick start (Windows 11)

1. Install **Python 3.11+** and **Ollama for Windows** from their official installers. Start Ollama and keep its background service running.
2. Open PowerShell in this repository:

   ```powershell
   Copy-Item .env.example .env
   py -3.11 -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   pip install -e .
   ollama pull qwen3:8b
   ollama pull qwen3:4b  # optional faster lane
   mate doctor
   mate serve
   ```

3. Open **http://127.0.0.1:8000**. The model loads on the first request. If your browser cannot connect, check that Ollama is running and that `mate doctor` reports it reachable.
4. For lower memory use, edit `.env` and set `MATE_PRIMARY_MODEL=qwen3:4b` and `MATE_NUM_CTX=4096`.

The terminal alternative is `mate chat`. Use `mate remember "I am working on ..." --category project` to add a fact directly. `mate --help` lists commands.

### Optional capabilities

- **Browser automation dependency:** `pip install -e ".[browser]"` then `playwright install chromium`. Browser page text extraction is read-only in this starter.
- **GitHub read access:** `pip install -e ".[github]"`, then put a narrowly-scoped GitHub token in your private `.env` as `GITHUB_TOKEN`. Do not commit `.env` or tokens.
- **Push-to-talk voice:** install `pip install -e ".[voice]"` to enable local faster-whisper transcription from the browser microphone. Reply speech can use an installed browser/OS voice; it is not a voice clone. Wake word and always-listening behavior are not implemented. See [docs/VOICE.md](docs/VOICE.md) for data handling and limits.
- **Windows desktop app and voice (prototype):** install `pip install -e ".[desktop]"`, then run `python -m mate.cli companion`. The standalone native Tk window and English-only push-to-talk path have not been verified on Rao's laptop and previously failed in user testing. “DADDY'S HOME” is not an active wake word. See [docs/VOICE.md](docs/VOICE.md).
- **MATE MCP integrations (optional):** install `pip install -e ".[mcp]"`, set `MATE_MCP_SERVERS_FILE` in `.env`, and configure only reviewed stdio servers/tools. MATE can expose selected OpenClaw conversation tools (including approval-gated sends) and a Freefall planner forced to dry-run; it is not a persistent channel handoff or live desktop-control integration. The MCP bridge has a local fixture test, but real OpenClaw/Freefall interoperability and Windows behavior are unverified.
- **OpenJarvis, OpenClaw, Ollama, Freefall:** MATE has an optional OpenJarvis inference adapter, while the OpenClaw helper separately registers Freefall MCP tools with a restricted allowlist. OpenJarvis voice, a persistent OpenClaw channel handoff, and Freefall desktop actions are not fully unified or Windows-validated. See [docs/OPENCLAW-FREEFALL.md](docs/OPENCLAW-FREEFALL.md).
- **Google Drive/Gmail, Dropbox, Supabase, Linear, Vercel:** credentials are not needed for the core and are not yet wired to user-facing tools. The architecture deliberately adds one connector at a time with minimal scopes and review gates.

### Run at login / 24-7 use

`mate serve` is a foreground process. The optional `mate companion` tray app manages MATE in the background for the current Windows login; it is not installed as a service and does not auto-start by default. If you choose, configure Windows Task Scheduler to run `run-companion.ps1` at your interactive user login. Ollama is normally a Windows background service. Disable sleep while plugged in if you need MATE available; lid close, sleep, reboot, Windows update, or power loss will interrupt it. The tray companion has no wake-word or background microphone capture yet.

## Safety, privacy, and current limits

- The local API currently has **no login**. Its safe default is `127.0.0.1`; do not bind to `0.0.0.0`, use a tunnel, or port-forward it.
- SQLite data under `data/` is local but **not encrypted by MATE**. Use Windows device encryption/BitLocker and a private Windows account; keep backups secure.
- Web search sends the search query to DuckDuckGo. Do not ask it to search with passwords, private message contents, or personal secrets.
- Shell commands and writes are approval-gated. Never approve a command or path you do not understand. Filesystem tools are limited to this project workspace.
- GitHub currently has read operations only. No email sending, social posting, payments, messaging, or irreversible operations are enabled.
- Windows UI Automation works only in the signed-in interactive desktop session; it cannot reliably control a locked screen or Windows service session. It is not screenshot/vision-based and may not expose every application's controls.
- MATE does not impersonate you in meetings. Any future meeting assistant should identify itself as an AI, use meeting-platform permissions, and require your explicit approval before transmitting speech or messages in your name. Voice likeness requires your own informed setup and should never be used to deceive others.
- Ollama and the agent can still produce incorrect output. Review decisions, code, and any outward-facing text.

## Development

```powershell
pip install -e ".[dev]"
pytest
ruff check mate tests
```

API health: `GET /api/health`; OpenAPI docs: `http://127.0.0.1:8000/api/docs`.

## Architecture

```text
Browser / CLI
    │
FastAPI local gateway ── approval queue
    │                         │
Bounded ReAct agent ───── Tool registry
    │                    ├── local files (workspace-only)
Ollama / OpenJarvis      ├── web fetch/search
(local inference)        ├── GitHub read-only (optional)
SQLite memory ──────────└── machine info/browser text
```

See [docs/ROADMAP.md](docs/ROADMAP.md) for a staged path from local chat to a dependable personal agent.
