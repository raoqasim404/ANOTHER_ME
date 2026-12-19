[CmdletBinding()]
param(
    [string]$Model = "qwen3:8b"
)

$ErrorActionPreference = "Stop"

foreach ($commandName in @("openclaw", "ollama", "freefall-windows")) {
    if (-not (Get-Command $commandName -ErrorAction SilentlyContinue)) {
        throw "'$commandName' was not found on PATH. Install it, open a new PowerShell window, and retry."
    }
}

$freefallClient = Get-Command freefall-windows -ErrorAction Stop
$freefallInstallDir = Split-Path -Parent (Split-Path -Parent $freefallClient.Source)
$freefallPython = Join-Path $freefallInstallDir "brain\python\python.exe"
if (-not (Test-Path -LiteralPath $freefallPython)) {
    throw "Freefall's bundled Python was not found at '$freefallPython'. Reinstall the official Windows MSI."
}

$ollamaOutput = & ollama list
if ($LASTEXITCODE -ne 0) {
    throw "Ollama is not responding. Start Ollama, then retry."
}
$installedModels = @(
    $ollamaOutput |
        Select-Object -Skip 1 |
        ForEach-Object { ($_ -split '\s+')[0] } |
        Where-Object { $_ }
)
if ($installedModels -notcontains $Model) {
    throw "Ollama model '$Model' is not installed. Run 'ollama pull $Model' first."
}

Write-Host "Selecting local Ollama model ollama/$Model in OpenClaw..."
& openclaw models set "ollama/$Model"
if ($LASTEXITCODE -ne 0) {
    throw "Could not select the local Ollama model. Complete 'openclaw onboard' with Ollama first."
}

Write-Host "Registering Freefall's local MCP server with OpenClaw..."
& openclaw mcp add freefall --command $freefallPython --arg=-I --arg=-B --arg=-m --arg=freefall.cli --arg=mcp --cwd $freefallInstallDir --include freefall_observe,freefall_run_task,freefall_task_status,freefall_tasks,freefall_stop
if ($LASTEXITCODE -ne 0) {
    throw "OpenClaw could not register Freefall. If it is already registered, run 'openclaw mcp doctor freefall --probe' to inspect it."
}

Write-Host "Probing the Freefall MCP connection..."
& openclaw mcp doctor freefall --probe
if ($LASTEXITCODE -ne 0) {
    throw "MCP probe failed. Check that Freefall's Windows MSI is installed and the OpenClaw Gateway can access its bundled Python."
}

Write-Host "Connected. OpenClaw uses Ollama for its model and Freefall is registered as an MCP tool server."
Write-Host "Review docs/OPENCLAW-FREEFALL.md for Freefall's separate planner setup and Windows preview limits."
