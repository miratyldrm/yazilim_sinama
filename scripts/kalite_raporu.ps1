# Kalite raporu: coverage + lizard + SonarQube taraması (#4, #27)
#
# Kullanım (proje kökünde, PowerShell):
#   .\scripts\kalite_raporu.ps1 -Token <sonar_token>
#
# SonarQube sunucusu açık olmalı (bkz. docs/kalite_araclari.md).
param(
    [string]$Token = $env:SONAR_TOKEN,
    [string]$ToolsDir = "$env:USERPROFILE\tools",
    [string]$SonarUrl = "http://localhost:9000"
)
$ErrorActionPreference = "Stop"
$python = ".\.venv\Scripts\python.exe"

Write-Host "1/3 Testler coverage ile çalıştırılıyor..."
& $python -m coverage run --source=app -m pytest
& $python -m coverage report
& $python -m coverage xml -q

Write-Host "2/3 lizard (Source Monitor yerine)..."
& $python -m lizard app

if (-not $Token) {
    Write-Host "SONAR_TOKEN verilmedi, SonarQube taraması atlandı."
    exit 0
}
Write-Host "3/3 SonarQube taraması..."
$scanner = Get-ChildItem "$ToolsDir\sonar-scanner-*\bin\sonar-scanner.bat" | Select-Object -First 1
# PowerShell 5.1 stderr satirlarini hata sayar; sonucu cikis koduna bakarak degerlendir
$ErrorActionPreference = "Continue"
& $scanner.FullName "-Dsonar.host.url=$SonarUrl" "-Dsonar.token=$Token" 2>&1 | ForEach-Object { "$_" }
if ($LASTEXITCODE -ne 0) { throw "sonar-scanner hata verdi (cikis kodu $LASTEXITCODE)" }
Write-Host "Sonuç: $SonarUrl/dashboard?id=rl-test-generation"
