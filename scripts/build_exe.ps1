# .exe paketleme (#29). Kullanım (proje kökünde): .\scripts\build_exe.ps1
$ErrorActionPreference = "Stop"
# PyInstaller ilerleme mesajlarını stderr'e yazar; Windows PowerShell 5.1'de bunlar "Stop" ile hata sayılır.
# Bu yüzden çağrı sırasında "Continue" kullanılır ve başarı çıkış koduyla denetlenir.
$ErrorActionPreference = "Continue"
& .\.venv\Scripts\python.exe -m PyInstaller app.spec --noconfirm --clean
if ($LASTEXITCODE -ne 0) { throw "PyInstaller başarısız (çıkış kodu $LASTEXITCODE)" }
$ErrorActionPreference = "Stop"
$out = "dist\RLTestUretimi"
# Kullanıcı verisi .exe'nin yanında aranır (bkz. app/core/config.py)
foreach ($d in "data\processed", "runs\models", "docs\results") { New-Item -ItemType Directory -Force "$out\$d" | Out-Null }
if (Test-Path data\processed\HumanEval.jsonl) { Copy-Item data\processed\HumanEval.jsonl "$out\data\processed\" }
# Ana deneyde (TestGenEval, seed 0) eğitilen ajan; Sonuçlar ekranındaki karşılaştırma bunu kullanır
if (Test-Path runs\models\dqn_TestGenEval_s0.zip) { Copy-Item runs\models\dqn_TestGenEval_s0.zip "$out\runs\models\" }
else { Write-Warning "runs\models\dqn_TestGenEval_s0.zip yok: Sonuçlar ekranında model seçilemez" }
# Deney Raporu ekranı deney sonuçlarını docs\results altında da arar
Copy-Item docs\results\* "$out\docs\results\"
Write-Host "Hazır: $out\RLTestUretimi.exe"
