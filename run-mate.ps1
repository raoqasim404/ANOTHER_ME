$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Repo
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Error "MATE environment missing. Follow the Quick start in README.md first."
}
& ".venv\Scripts\mate.exe" serve
