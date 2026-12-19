# OpenClaw + Ollama + Freefall

This repository's recommended experiment is to use **OpenClaw as the assistant/runtime**, **Ollama as the local model provider**, and **Freefall as an optional screen/desktop MCP tool**. This is an integration between separately installed projects; it does not copy or fork their source into MATE. The Windows Freefall client is explicitly a preview, so verify its supported actions on your own machine before depending on it.

- [OpenClaw](https://github.com/openclaw/openclaw) — assistant gateway, sessions, channels, and tool policies.
- [Freefall](https://github.com/walidboulanouar/freefall) — MIT-licensed voice/screen agent with a stdio MCP server and local model support.
- [Ollama](https://ollama.com/) — local model runtime.

## Windows setup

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

   This uses OpenClaw's CLI to update the user's OpenClaw settings; it does not change MATE's `.env`. The script requires `openclaw`, `ollama`, and Freefall's `freefall-windows` command on PATH. The Windows MSI does **not** install a `freefall` CLI command; the helper locates the MSI's bundled Python and registers `python -I -B -m freefall.cli mcp` as OpenClaw's stdio server. If the MCP probe fails, rerun `openclaw mcp doctor freefall --probe` and check that the MSI's `brain\\python\\python.exe` exists.

   Manual equivalent (after installing Freefall):

   ```powershell
   $client = (Get-Command freefall-windows).Source
   $install = Split-Path -Parent (Split-Path -Parent $client)
   $python = Join-Path $install "brain\\python\\python.exe"
   openclaw models set ollama/qwen3:8b
   openclaw mcp add freefall --command $python --arg=-I --arg=-B --arg=-m --arg=freefall.cli --arg=mcp --cwd $install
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
- MCP probe cannot launch Freefall: verify the MSI's `brain\\python\\python.exe` exists next to the `bin\\freefall-windows.exe` install, then run `openclaw mcp doctor freefall --probe`. The helper configures OpenClaw to invoke Freefall's bundled `freefall.cli` module directly.
- Assistant is slow or invents tool calls: test the model directly first, then try an installed model with stronger tool-use support or reduce context/workload. Do not work around repeated model failures by giving broader host permissions.
