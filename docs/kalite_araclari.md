# Kalite Araçları (#4)

Durum: 24 Ekim 2026, commit `a100308` üzerinde ölçüldü.

## 1. SonarQube

**Sürüm:** SonarQube Community Build 26.10, sonar-scanner CLI 8.2.

**Kurulum.** Şartname taslağında SonarQube için Java 17 öngörülmüştü. 26.x sürümü Java 21 istiyor; makinede Java 8 olduğu ve Docker bulunmadığı için taşınabilir (zip) kurulum yapıldı. Sistemdeki Java 8'e dokunulmadı.

| Bileşen | Konum |
|---|---|
| Temurin JDK 21 | `%USERPROFILE%\tools\jdk-21.0.12.1+1` |
| SonarQube | `%USERPROFILE%\tools\sonarqube-26.10.0.133078` |
| sonar-scanner (kendi JRE'siyle) | `%USERPROFILE%\tools\sonar-scanner-8.2.0.6438-windows-x64` |

**Sunucuyu başlatma** (PowerShell):

```powershell
$env:SONAR_JAVA_PATH = "$env:USERPROFILE\tools\jdk-21.0.12.1+1\bin\java.exe"
& "$env:USERPROFILE\tools\sonarqube-26.10.0.133078\bin\windows-x86-64\StartSonar.bat"
```

Birkaç dakika sonra http://localhost:9000 açılır. İlk girişte `admin / admin` sorulur ve şifre değiştirilir. Tarama için **My Account → Security** sayfasından bir token üretilir.

**Tarama:** `.\scripts\kalite_raporu.ps1 -Token <token>`. Ayarlar `sonar-project.properties` dosyasında; kapsam raporu `coverage.xml` üzerinden okunur.

**Sonuç:**

| Ölçüt | Değer |
|---|---|
| Quality Gate | Geçti (Sonar way) |
| Bug | 0 |
| Güvenlik açığı | 0 |
| Security hotspot | 0 |
| Code smell | 0 |
| Tekrar eden satır | %0,0 |
| Test kapsamı | %93,1 |
| Güvenilirlik / Güvenlik / Bakım notu | A / A / A |
| Kod satırı (ncloc) | 646 |
| Cognitive complexity (toplam) | 69 |

Ekran görüntüsü: `docs/screenshots/sonarqube_genel.png`

## 2. Source Monitor

Source Monitor (Campwood Software) **Python'u desteklemiyor**. Desteklediği diller C++, C, C#, VB.NET, Java, Delphi, Visual Basic 6 ve HTML. Üreticinin sitesine (campwoodsw.com) 24 Ekim 2026'da erişilemedi; bulunan tek kurulum dosyası üçüncü taraf bir sitedeydi ve güvenlik nedeniyle kullanılmadı.

Şartnamenin risk tablosunda öngörüldüğü gibi, aynı türde metrikleri (satır sayısı, cyclomatic complexity, fonksiyon sayısı ve uzunluğu) Python için üreten **lizard** kullanıldı. radon ile hesaplanan uygulama içi metrikler (US2) de bu raporu tamamlar.

**lizard sonucu** (`python -m lizard app`):

| Ölçüt | Değer |
|---|---|
| Analiz edilen dosya | 11 |
| Fonksiyon | 37 |
| Toplam NLOC | 468 |
| Ortalama NLOC / fonksiyon | 8,8 |
| Ortalama CCN | 2,9 |
| Eşik aşımı (CCN > 15) | 0 |

## 3. Test kapsamı (coverage.py)

`python -m coverage run --source=app -m pytest` ile 14 test, %93 satır kapsamı. Kapsam dışı kalan başlıca dosya `app/main.py` (giriş noktası). Testler pencereyi doğrudan oluşturuyor.
