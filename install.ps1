# Installs everything savedddd needs on Windows. Safe to run again.
# Usage: powershell -ExecutionPolicy Bypass -File install.ps1 [-Yes] [-NoModels]
param([switch]$Yes, [switch]$NoModels)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
# The desktop app's Code tab cannot share files it puts in AppData, so keep Python outside it.
if (-not $env:UV_PYTHON_INSTALL_DIR) { $env:UV_PYTHON_INSTALL_DIR = Join-Path $HOME '.local\share\uv\python' }
$env:Path = (Join-Path $HOME '.local\bin') + [IO.Path]::PathSeparator + $env:Path

function Stop-Setup($message) { [Console]::Error.WriteLine($message); exit 1 }
function Test-Command($name) { [bool](Get-Command $name -ErrorAction SilentlyContinue) }
function Confirm-Install($question) {
  if ($Yes) { return }
  if ((Read-Host "$question [Y/n]") -match '^[Nn]') { Stop-Setup 'Stopped. Nothing more was installed.' }
}
function Invoke-Installer($url) {
  powershell -NoProfile -ExecutionPolicy Bypass -c "irm $url | iex"
  if ($LASTEXITCODE) { Stop-Setup "The installer from $url did not finish. Run this again." }
}

if ([Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64') {
  Stop-Setup 'This needs a 64-bit Intel or AMD computer. The search index has no version for ARM.'
}

Write-Host '1. uv'
if (-not (Test-Command uv)) {
  Confirm-Install 'Install uv, which manages Python, from astral.sh?'
  Invoke-Installer 'https://astral.sh/uv/install.ps1'
}

Write-Host '2. Claude Code'
if (-not (Test-Command claude)) {
  Confirm-Install 'Install Claude Code from claude.ai? The daily update needs it, even if you use Claude Desktop.'
  Invoke-Installer 'https://claude.ai/install.ps1'
}

$system = Join-Path $env:SystemRoot 'System32'
if (-not ((Test-Path (Join-Path $system 'msvcp140.dll')) -and (Test-Path (Join-Path $system 'vcruntime140_1.dll')))) {
  Write-Host 'Visual C++ Runtime'
  Confirm-Install 'Install the Visual C++ Runtime from Microsoft? The models need it. Windows will ask for permission.'
  if (-not (Test-Command winget)) { Stop-Setup 'Get it from https://aka.ms/vs/17/release/vc_redist.x64.exe, then run this again.' }
  winget install --exact --id Microsoft.VCRedist.2015+.x64 --accept-source-agreements --accept-package-agreements
  if ($LASTEXITCODE) { Stop-Setup 'The Visual C++ Runtime did not install. Run this again and allow it when Windows asks.' }
}

Write-Host '3. Python packages (about 2 GB)'
uv sync --locked --managed-python
if ($LASTEXITCODE) { Stop-Setup 'The Python packages did not install. Run this again.' }

if (-not $NoModels) {
  Write-Host '4. Models (about 7 GB)'
  uv run savedddd models
  if ($LASTEXITCODE) { Stop-Setup 'The models did not download. Run this again.' }
}

if (-not (Test-Path (Join-Path $env:ProgramFiles 'Mozilla Firefox\firefox.exe'))) {
  Write-Host 'Firefox was not found. Get it from https://www.mozilla.org/firefox, not the Microsoft Store.'
}
Write-Host ''
Write-Host 'Installed. Next: follow SETUP.md from step 5, or ask your AI tool to.'
