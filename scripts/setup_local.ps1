param(
    [ValidateSet("e2", "e3", "combined")]
    [string]$Profile = "combined",
    [switch]$SkipJava,
    [switch]$PrepareFaceNet
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Venv = if ($env:VENV_DIR) { $env:VENV_DIR } else { Join-Path $Root ".venv\$Profile" }

switch ($Profile) {
    "e2" { $Requirements = Join-Path $Root "requirements-e2.txt" }
    "e3" { $Requirements = Join-Path $Root "requirements-e3.txt" }
    "combined" { $Requirements = Join-Path $Root "requirements.txt" }
}

New-Item -ItemType Directory -Force -Path (Split-Path $Venv) | Out-Null
if (-not (Test-Path (Join-Path $Venv "Scripts\python.exe"))) {
    if ($env:PYTHON_BIN) {
        & $env:PYTHON_BIN -m venv $Venv
    } else {
        & py -3.12 -m venv $Venv
    }
}
$VenvPython = Join-Path $Venv "Scripts\python.exe"
& $VenvPython -m pip install --upgrade pip
& $VenvPython -m pip install -r $Requirements
& $VenvPython -m pip check

if (-not (Test-Path (Join-Path $Root ".env"))) {
    function New-Secret {
        $bytes = New-Object byte[] 32
        [Security.Cryptography.RandomNumberGenerator]::Fill($bytes)
        return [Convert]::ToBase64String($bytes)
    }
    @(
        "# Généré localement par scripts/setup_local.ps1. Ne pas committer."
        "APP_MASTER_KEY=$(New-Secret)"
        "AUDIT_HMAC_KEY=$(New-Secret)"
        "SESSION_SECRET=$(New-Secret)"
        "SECURITY_DB_PATH=biomedid_security.db"
    ) | Set-Content -Encoding utf8 (Join-Path $Root ".env")
    Write-Host "Secrets locaux générés dans .env (ignoré par Git)."
}

if (-not $SkipJava -and $Profile -ne "e2") {
    if (-not (Get-Command java -ErrorAction SilentlyContinue)) {
        throw "Java 17 est requis pour fingerprint-engine."
    }
    if (-not (Get-Command mvn -ErrorAction SilentlyContinue)) {
        throw "Maven 3.9+ est requis pour fingerprint-engine."
    }
    & mvn -B -ntp -f (Join-Path $Root "fingerprint-engine\pom.xml") clean package
}

$TorchHome = Join-Path $Root ".venv\torch"
New-Item -ItemType Directory -Force -Path $TorchHome | Out-Null
Write-Host "Pour le modèle FaceNet : TORCH_HOME=$TorchHome"
if ($PrepareFaceNet) {
    $env:TORCH_HOME = $TorchHome
    & $VenvPython -c "from backend.app.biometrics.face import FaceEngine; FaceEngine()"
}

Write-Host "Installation terminée pour le profil $Profile."
Write-Host "Avant uvicorn : `$env:APP_MASTER_KEY, `$env:AUDIT_HMAC_KEY et `$env:SESSION_SECRET doivent être exportés."
Write-Host "Puis : $VenvPython -m uvicorn backend.app.main:app --reload"
