# Local assistant stack: OpenJarvis / OpenClaw + Ollama + Freefall

This repository is evaluating a **single primary assistant runtime**, backed by **Ollama** and optionally connected to **Freefall** as a screen/desktop MCP tool. These projects remain separate installs; this repo does not copy or fork their code.

- [OpenJarvis](https://github.com/open-jarvis/OpenJarvis) — Apache-2.0 local-first Python assistant framework; its project documents a native Windows installer, Ollama setup, an explicit CLI voice mode, and an MCP client for external tools.
- [OpenClaw](https://github.com/openclaw/openclaw) — assistant gateway with a broader chat-channel ecosystem and MCP client.
- [Freefall](https://github.com/walidboulanouar/freefall) — MIT-licensed screen/desktop agent with an MCP server and local model support.
- [Ollama](https://ollama.com/) — local model runtime.

## Integration status

- **Implemented in this repository:** optional MATE → OpenJarvis local chat/tool-call inference adapter, plus an opt-in MATE stdio MCP bridge with explicit tool allowlists, approvals, and a Freefall dry-run restriction. The bridge has a local fixture test; real OpenClaw/Freefall interoperability is not yet verified.
- **Not yet integrated into one MATE experience:** OpenJarvis CLI voice, OpenJarvis MCP tools, and a persistent OpenClaw channel/session handoff.
- **Not Windows-validated:** startup, model routing, voice recognition, tool calling, or Freefall behavior on Rao's laptop.

## Which assistant should be the “brain”?

**OpenJarvis is now the first candidate I recommend testing for Rao's local voice-first goal.** Its docs describe explicit speech input/output in `jarvis chat --voice`, local model support, and external MCP tools, so it can connect to Freefall directly without putting OpenClaw in the middle. The voice mode is not a wake-word service: it requires an explicit CLI interaction, and its accuracy/latency have not been tested on Rao's Windows laptop.

Choose **OpenClaw** instead if cross-app messaging channels, Gateway sessions, and its larger connector ecosystem are the priority. OpenClaw + Ollama + Freefall is still supported by the helper in this repo. Avoid running OpenJarvis and OpenClaw as co-equal agents at first; that duplicates prompts, tool policies, and memory and makes failures harder to diagnose.

A low-risk sequence is: install and test one assistant with text → verify local model routing → test explicit voice → only then connect Freefall MCP with a limited tool whitelist. Freefall's Windows build is preview and its current desktop action support is restricted; do not assume it can reliably click/type on Windows.

## First try: OpenJarvis + Ollama + Freefall

MATE now has an optional **OpenJarvis inference adapter**. It sends chat and tool-call requests to OpenJarvis's local OpenAI-compatible API, while MATE retains its own memory, tool registry, and approval checks. It does not yet embed OpenJarvis's CLI voice session or learn from its evaluation traces; test those features through OpenJarvis itself first.

1. Review OpenJarvis's [Windows installation instructions](https://open-jarvis.github.io/OpenJarvis/getting-started/install/) and installer before running it. The project offers a native Windows installer that sets up Ollama and a starter model; this is separate from MATE's Python environment.
2. In a fresh PowerShell window, check model/runtime health and test normal text chat before enabling tools:

   ```powershell
   jarvis doctor
   jarvis init --preset chat-simple --force
   jarvis ask "Reply with exactly: local model ready"
   ```

   `chat-simple` intentionally has no tools. For an agent that can consume MCP tools, use OpenJarvis's `orchestrator` or `native_react` agent. Voice is explicit CLI voice mode (`jarvis chat --voice`), not an always-on listener or “DADDY'S HOME” wake word. Install/verify its documented desktop/speech dependencies first; we have not tested Windows audio quality or latency.
3. To use OpenJarvis as MATE's local inference service, run this in a separate terminal (keep it bound to loopback):

   ```powershell
   jarvis serve --host 127.0.0.1 --port 8010 --engine ollama --model qwen3:8b --agent orchestrator
   ```

   In MATE's private `.env`, set `MATE_BRAIN_BACKEND=openjarvis`, `OPENJARVIS_BASE_URL=http://127.0.0.1:8010/v1`, and `MATE_PRIMARY_MODEL=qwen3:8b`; then run `mate doctor` and `mate chat`. MATE sends tool schemas to OpenJarvis and executes returned calls through MATE's existing approval policy; OpenJarvis does not execute MATE's tools itself. Revert to `MATE_BRAIN_BACKEND=ollama` to bypass the adapter.


## Optional MATE MCP connections

This is independent of the OpenJarvis inference setup above. It lets MATE expose selected OpenClaw channel tools and Freefall planning/status tools in MATE chat. It is not a persistent channel handoff: MATE does not become an OpenClaw Gateway client or receive inbound channel events on its own.

1. Install Freefall's official Windows MSI only after reviewing its unsigned installer and preview status. OpenClaw's `mcp serve` requires a running, configured local Gateway and available routed conversations.
2. In MATE's private `.env`, set `MATE_MCP_SERVERS_FILE=./data/mcp-servers.json`, then install the optional MCP dependency in MATE's project environment:

   ```powershell
   pip install -e ".[mcp]"
   ```

3. Create the config below and adjust install paths. MATE starts each configured command as a subprocess, so only list commands and servers you trust. It passes only common runtime variables (such as `PATH` and Windows user paths), not the whole MATE process environment; add any additional required variables explicitly under that server's `env` object. Explicitly allowlisted tools are still subject to MATE approval except the listed read/status tools. This example allows OpenClaw conversation reads plus **approval-gated** sends, and Freefall's **approval-gated dry-run planner only**. It omits Freefall's direct action, mode-change, and image-observation tools, and OpenClaw's permission-response tools. On Windows, run OpenClaw MCP through `cmd.exe` because the npm launcher is commonly a `.cmd` file; adjust executable paths if your installs differ.

   ```json
   {
     "servers": [
       {
         "name": "openclaw",
         "command": "cmd.exe",
         "args": ["/d", "/s", "/c", "openclaw mcp serve"],
         "allow_tools": [
           "conversations_list", "conversation_get", "messages_read",
           "events_poll", "events_wait", "messages_send"
         ],
         "no_approval_tools": [
           "conversations_list", "conversation_get", "messages_read",
           "events_poll", "events_wait"
         ]
       },
       {
         "name": "freefall",
         "command": "C:\\Program Files\\Freefall\\brain\\python\\python.exe",
         "args": ["-I", "-B", "-m", "freefall.cli", "mcp"],
         "cwd": "C:\\Program Files\\Freefall",
         "allow_tools": [
           "freefall_run_task", "freefall_task_status", "freefall_tasks", "freefall_stop"
         ],
         "no_approval_tools": ["freefall_task_status", "freefall_tasks"]
       }
     ]
   }
   ```

   MATE forces `freefall_run_task` to `dry-run`, selects `ollama:<MATE_PRIMARY_MODEL>` as its planner, and still requires approval before calling it. This integration config only controls which tools are offered to MATE; a live MCP server may advertise different names. Check MATE's health output and logs for failed connections or allowlisted names missing from a server. MCP output is treated as untrusted text and capped. Do not assume server execution or screen-capture behavior has been tested on Windows.

## OpenClaw route (alternative)

1. Install Ollama and OpenClaw using their official instructions. OpenClaw's Windows installer/onboarding is the preferred path. Restart PowerShell after installing tools so their PATH updates are visible.
2. Install Freefall from its [official releases](https://github.com/walidboulanouar/freefall/releases/latest). Its Windows MSI is unsigned and Windows/Linux support is marked preview by Freefall; only install it if you are comfortable reviewing the publisher/release and accepting that preview status.
3. In a fresh PowerShell window, confirm Ollama works and install a model. Example using the model already used by this project:

   ```powershell
   ollama list
   ollama pull qwen3:8b
   ```

   Local model tool use, speed, and answer quality depend on the exact model and laptop. Ollama being local does not guarantee that a small model will reliably follow OpenClaw's tool instructions.
4. Run `openclaw onboard` and choose **Ollama / local model**. Keep Ollama's native base URL `http://127.0.0.1:11434` (do **not** append `/v1` for OpenClaw's native Ollama provider). Finish onboarding and verify the model before connecting desktop tools:

   ```powershell
   openclaw models list --provider ollama
   openclaw agent --local --agent main --message "Reply with exactly: local model ready"
   ```

5. From the repository root, register the local Freefall MCP server and explicitly select the Ollama model:

   ```powershell
   .\scripts\connect-openclaw-freefall.ps1 -Model qwen3:8b
   ```

   This uses OpenClaw's CLI to update the user's OpenClaw settings; it does not change MATE's `.env`. The script requires `openclaw`, `ollama`, and Freefall's `freefall-windows` command on PATH. The Windows MSI does **not** install a `freefall` CLI command; the helper locates the MSI's bundled Python and registers `python -I -B -m freefall.cli mcp` as OpenClaw's stdio server. If the MCP probe fails, rerun `openclaw mcp doctor freefall --probe` and check that the MSI's `brain\python\python.exe` exists.

   Manual equivalent (after installing Freefall; the tool filter omits direct action/mode-changing tools):

   ```powershell
   $client = (Get-Command freefall-windows).Source
   $install = Split-Path -Parent (Split-Path -Parent $client)
   $python = Join-Path $install "brain\python\python.exe"
   openclaw models set ollama/qwen3:8b
   openclaw mcp add freefall --command $python --arg=-I --arg=-B --arg=-m --arg=freefall.cli --arg=mcp --cwd $install --include freefall_observe,freefall_run_task,freefall_task_status,freefall_tasks,freefall_stop
   openclaw mcp doctor freefall --probe
   ```

6. To keep Freefall's **own planner** local too, configure its user-level `~/.config/freefall/config.toml` (on Windows, under your user home directory) with your installed Ollama model. Freefall has a separate model setting from OpenClaw:

   ```toml
   provider = "ollama:qwen3:8b"
   decider = "local"
   ```

   The `local` decider uses Freefall's offline heuristic. If you omit this setting, Freefall's documented default planner/decider may use hosted providers; do not assume installing OpenClaw makes Freefall local. Restart Freefall/OpenClaw after changing configuration.

## Voice and Windows capability limits

Freefall advertises push-to-talk voice and local speech models, but its current Windows build is a preview, not the same polished native voice companion described for macOS. Its Windows MSI's included feature set and local speech-model support should be verified on the actual PC. Do not expect the phrase “DADDY'S HOME” to be a working wake word: neither this repository nor the documented Freefall workflow activates that phrase.

Freefall's documented local speech options include `whisper:small` and `parakeet:v3` when the required speech runtime/model is installed. If you configure local STT, confirm that the Windows build supports the selected engine before using it; otherwise voice may use the configured hosted transcription provider or fail. The transcribed request, screenshots, and model prompts may go to different services depending on both OpenClaw's and Freefall's separate provider settings.

The current Freefall Windows runner documents Drive mode as unavailable. Its MCP `freefall_run_task` can start work and other tools can observe, inspect status, or stop; a no-app local MCP session is dry-run only. Treat this as a way to experiment and inspect proposed actions, **not a promise of reliable arbitrary desktop control**. Check the upstream [Windows client notes](https://github.com/walidboulanouar/freefall/tree/main/clients/windows) and [Freefall MCP guide](https://github.com/walidboulanouar/freefall#use-it-from-other-agents-mcp) for changes before using it.

## Security and privacy

- OpenClaw tools can run on the host unless sandboxing/tool policies are configured. Keep the Gateway local, enable sandboxing for untrusted sessions, and do not connect public chat channels or install third-party skills until you have reviewed the security guide.
- A screen agent can expose everything visible on the selected screen/window to its configured model provider. Use Ollama/local providers in **both** OpenClaw and Freefall if you require screen images and prompts to stay on this PC; verify each setting independently. Screen capture, speech, and tool execution begin only when the relevant application/session is started, but the exact consent behavior is version-specific.
- Start with read-only/preview tasks. Inspect the screen yourself and approve consequential actions. Do not point agents at password managers, banking, or sensitive accounts.
- Local inference still consumes laptop memory/CPU and may be slow. Voice recognition and tool success need testing on Rao's Windows laptop; this repository cannot claim that its quality or latency has been validated there.

## Troubleshooting

- `openclaw models set` fails: finish `openclaw onboard` with Ollama first, verify Ollama is running and the model appears in `ollama list`, then retry.
- `freefall-windows` is not found: install the official Freefall Windows MSI, open a new PowerShell window, and check `Get-Command freefall-windows`.
- MCP probe cannot launch Freefall: verify the MSI's `brain\python\python.exe` exists next to the `bin\freefall-windows.exe` install, then run `openclaw mcp doctor freefall --probe`. The helper configures OpenClaw to invoke Freefall's bundled `freefall.cli` module directly.
- Assistant is slow or invents tool calls: test the model directly first, then try an installed model with stronger tool-use support or reduce context/workload. Do not work around repeated model failures by giving broader host permissions.
