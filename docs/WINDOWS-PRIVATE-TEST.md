# Private Windows test install (F: drive)

This is a local test build, not a public release. Do not expose the web server beyond `127.0.0.1`. No credentials are included.

## Extract and install

1. Download `MATE-private-test.zip` from the Arena file viewer and save it in Downloads.
2. In PowerShell, run:

```powershell
$Root = "F:\MATE"
$Zip = Join-Path $env:USERPROFILE "Downloads\MATE-private-test.zip"
$App = Join-Path $Root "app"

New-Item -ItemType Directory -Force -Path `
  $App, "$Root\data", "$Root\pip-cache", "$Root\models" | Out-Null
Expand-Archive -LiteralPath $Zip -DestinationPath $App -Force

$env:OLLAMA_MODELS = "$Root\models"
$env:MATE_DATA_DIR = "$Root\data"
$env:MATE_MEMORY_DB = "$Root\data\mate.db"
$env:MATE_HOST = "127.0.0.1"
$env:PIP_CACHE_DIR = "$Root\pip-cache"

Set-Location $App
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Ollama must already be installed and running, with `qwen3:8b` available (`ollama list`). The Ollama background app must have `OLLAMA_MODELS=F:\MATE\models` in its user environment, then be restarted, so future model operations continue using F:.

## Start and test

```powershell
mate doctor
mate serve
```

Open `http://127.0.0.1:8000`. Try:

1. `What are you, and what do you remember about me?` — checks identity grounding and that the chat uses the local model.
2. `Remember that I prefer short answers.` — checks fact storage; refresh the page and inspect the memory panel.
3. If you want to test approvals, request a shell command and inspect its exact arguments before approving. Do not approve a command you don't understand.

The `/api/chat/stream` route streams chat tokens, including while the agent performs tool steps. This has only been tested with a mocked Ollama stream in the repository test suite; verify it against your Windows Ollama before relying on it.

## Stop and inspect

- Stop the foreground server with `Ctrl+C`.
- Conversation and memory data are under `F:\MATE\data`.
- Keep this server on loopback. It has no login/authentication and is not ready for LAN or internet access.
- This is a prototype. Review all approval prompts. Do not use it to send messages, operate accounts, attend meetings, or make high-impact decisions.
