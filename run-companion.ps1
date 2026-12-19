$ErrorActionPreference = "Stop"
$Repo = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Repo
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Error "MATE environment missing. Follow the Quick start in README.md first."
}
if (-not (Test-Path ".venv\Scripts\mate.exe")) {
    Write-Error "MATE CLI missing. Install the project with: .\.venv\Scripts\python.exe -m pip install -e .[desktop]"
}
& ".venv\Scripts\mate.exe" companion
