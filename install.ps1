param(
    [string]$Pob2Dir = "$env:APPDATA\Path of Building Community (PoE2)",
    [switch]$SkipGlobalInstall,
    [switch]$SkipSmokeTest
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ArchDir  = Join-Path $RepoRoot "pob2-architect"
$VenvDir  = Join-Path $ArchDir ".venv"
$VenvPy   = Join-Path $VenvDir "Scripts\python.exe"
$McpPy    = (Join-Path $ArchDir "src\mcp_server.py") -replace '\\', '/'

Write-Host "=== PathOfAI (poe2-build-architect) Installer ===" -ForegroundColor Cyan

# 1. Verify Python 3.11+
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw "Python 3.11+ nao encontrado no PATH. Instale em https://www.python.org/downloads/ marcando 'Add Python to PATH'."
}
$pyVer = python -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')"
Write-Host "[1/5] Python detectado: $pyVer" -ForegroundColor Green

# 2. Verify Path of Building Community (PoE2)
if (-not (Test-Path (Join-Path $Pob2Dir "lua51.dll"))) {
    throw "Path of Building Community (PoE2) nao encontrado em '$Pob2Dir'. Instale e abra o PoB2 uma vez antes de rodar o instalador (ou passe -Pob2Dir 'C:\caminho\do\PoB2')."
}
Write-Host "[2/5] Path of Building (PoE2) detectado em: $Pob2Dir" -ForegroundColor Green

# 3. Create isolated venv & install requirements
if (-not (Test-Path $VenvPy)) {
    Write-Host "[3/5] Criando ambiente virtual em pob2-architect\.venv ..." -ForegroundColor Yellow
    python -m venv $VenvDir
}
Write-Host "[3/5] Instalando dependencias Python (Pillow + poe2brain) ..." -ForegroundColor Yellow
& $VenvPy -m pip install --upgrade pip --quiet
& $VenvPy -m pip install -r (Join-Path $RepoRoot "requirements.txt")

# 4. Build local PoE2 SQLite knowledge DB from user's installed PoB2
$env:POB2_APP_DIR = $Pob2Dir
Write-Host "[4/5] Indexando base de conhecimento local (poe2.db) a partir do seu PoB2 ..." -ForegroundColor Yellow
& $VenvPy (Join-Path $ArchDir "knowledge\build_knowledge_db.py")

# 5. Register global Skill + MCP server in Antigravity (~/.gemini/config/)
if (-not $SkipGlobalInstall) {
    $GeminiCfgDir = Join-Path $env:USERPROFILE ".gemini\config"
    $GlobalSkillDir = Join-Path $GeminiCfgDir "skills\poe2-build-architect"
    New-Item -ItemType Directory -Force -Path $GlobalSkillDir | Out-Null
    Copy-Item (Join-Path $RepoRoot ".agents\skills\poe2-build-architect\SKILL.md") -Destination (Join-Path $GlobalSkillDir "SKILL.md") -Force

    $McpConfigPath = Join-Path $GeminiCfgDir "mcp_config.json"
    $VenvPyPosix = $VenvPy -replace '\\', '/'
    & $VenvPy -c "
import json, pathlib
cfg_path = pathlib.Path(r'$McpConfigPath')
cfg_path.parent.mkdir(parents=True, exist_ok=True)
data = {}
if cfg_path.exists():
    try:
        data = json.loads(cfg_path.read_text(encoding='utf-8'))
    except Exception:
        data = {}
data.setdefault('mcpServers', {})
data['mcpServers']['pob2-architect'] = {
    'command': '$VenvPyPosix',
    'args': ['-u', '$McpPy'],
}
cfg_path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
"
    Write-Host "[5/5] Skill global (/poe2-build-architect) e MCP (pob2-architect) registrados em $GeminiCfgDir" -ForegroundColor Green
}

if (-not $SkipSmokeTest) {
    Write-Host "`nExecutando teste de verificacao (test_smoke.py) ..." -ForegroundColor Cyan
    & $VenvPy (Join-Path $ArchDir "tests\test_smoke.py")
}

Write-Host "`nInstalacao concluida! Reinicie/atualize o Antigravity e chame /poe2-build-architect em qualquer conversa." -ForegroundColor Cyan
