<#
  Prepares a new computer for the "news" project (seamless video loops with Claude).
  Run this inside the copied project folder:
      powershell -ExecutionPolicy Bypass -File .\_migracao\instalar.ps1
  Simulation (changes nothing):
      powershell -ExecutionPolicy Bypass -File .\_migracao\instalar.ps1 -Simular

  What it does:
    1. Installs Python 3.12 and FFmpeg with winget (if missing) and numpy with pip
    2. Installs the loop-video skill in %USERPROFILE%\.claude\skills\loop-video
    3. Copies Claude's memory for this project into
       %USERPROFILE%\.claude\projects\<encoded-path>\memory
    4. Creates the loop\ and originals\ folders if they are missing
#>
param([switch]$Simular)
$ErrorActionPreference = 'Stop'
$kit     = $PSScriptRoot
$projeto = (Resolve-Path (Join-Path $kit '..')).Path
$claude  = Join-Path $env:USERPROFILE '.claude'

function Step($msg) { Write-Host "`n== $msg" -ForegroundColor Cyan }
function Act($desc, [scriptblock]$code) {
    if ($Simular) { Write-Host "  [simulacao] $desc" -ForegroundColor Yellow }
    else { Write-Host "  $desc"; & $code }
}
function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')
}
function Has($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

Write-Host "Projeto: $projeto"

# 1. Dependencias -----------------------------------------------------------
Step 'Dependencias'
if (-not (Has 'winget')) { Write-Warning 'winget nao encontrado. Instale "App Installer" pela Microsoft Store e rode de novo.' }

$py = (Has 'python') -and ((& python --version 2>&1) -match 'Python 3')
if ($py) { Write-Host "  Python ok: $(& python --version 2>&1)" }
else {
    Act 'Instalando Python 3.12 (winget)' { winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements; Refresh-Path }
}

if (Has 'ffmpeg') { Write-Host '  FFmpeg ok' }
else {
    Act 'Instalando FFmpeg (winget Gyan.FFmpeg)' { winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements; Refresh-Path }
}

$np = $false
if (Has 'python') {
    $ErrorActionPreference = 'Continue'
    try { & python -c "import numpy" 2>$null | Out-Null; $np = ($LASTEXITCODE -eq 0) } catch { $np = $false }
    $ErrorActionPreference = 'Stop'
}
if ($np) { Write-Host '  numpy ok' }
else { Act 'Instalando numpy (pip)' { & python -m pip install --user numpy } }

# 2. Skill -------------------------------------------------------------------
Step 'Skill loop-video'
$origSkill = Join-Path $kit 'skill\loop-video'
$destSkill = Join-Path $claude 'skills\loop-video'
if (Test-Path $destSkill) {
    $bak = "$destSkill.bak-$(Get-Date -Format yyyyMMdd-HHmmss)"
    Act "Skill ja existe; backup em $bak" { Move-Item $destSkill $bak }
}
Act "Copiando skill para $destSkill" {
    New-Item -ItemType Directory -Force (Split-Path $destSkill) | Out-Null
    Copy-Item $origSkill $destSkill -Recurse
}

# 3. Memoria -----------------------------------------------------------------
Step 'Memoria do Claude para este projeto'
$codificado = $projeto -replace '[^a-zA-Z0-9]', '-'
$destMem = Join-Path $claude "projects\$codificado\memory"
Write-Host "  Pasta de memoria: $destMem"
Act 'Criando pasta de memoria' { New-Item -ItemType Directory -Force $destMem | Out-Null }
Get-ChildItem (Join-Path $kit 'memoria') -Filter *.md | Where-Object Name -ne 'MEMORY.md' | ForEach-Object {
    $alvo = Join-Path $destMem $_.Name
    if (Test-Path $alvo) { Write-Host "  ja existe, mantido: $($_.Name)" }
    else { $f = $_; Act "Copiando $($f.Name)" { Copy-Item $f.FullName $alvo } }
}
$idxOrig = Join-Path $kit 'memoria\MEMORY.md'
$idxDest = Join-Path $destMem 'MEMORY.md'
$atuais = if (Test-Path $idxDest) { Get-Content $idxDest -Encoding UTF8 } else { @() }
$novas = Get-Content $idxOrig -Encoding UTF8 | Where-Object { $_.Trim() -and ($atuais -notcontains $_) }
foreach ($l in $novas) { Act "Indice: $l" { Add-Content $idxDest $l -Encoding UTF8 } }

# 4. Pastas ------------------------------------------------------------------
Step 'Estrutura de pastas'
foreach ($d in 'loop','originals') {
    $p = Join-Path $projeto $d
    if (Test-Path $p) { Write-Host "  $d\ ok" } else { Act "Criando $d\" { New-Item -ItemType Directory $p | Out-Null } }
}

# Verificacao ----------------------------------------------------------------
Step 'Verificacao'
Refresh-Path
foreach ($c in 'python','ffmpeg','ffprobe') { Write-Host ("  {0,-8} {1}" -f $c, $(if (Has $c) {'ok'} else {'FALTANDO (abra um novo terminal e rode de novo)'})) }
Write-Host ("  skill    {0}" -f $(if (Test-Path (Join-Path $destSkill 'SKILL.md')) {'ok'} else {'FALTANDO'}))
Write-Host "`nPronto. Abra o Claude Desktop, aba Code, selecione a pasta:`n  $projeto" -ForegroundColor Green
