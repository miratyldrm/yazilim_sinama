# Kalite Araçları (#4)

Durum: SonarQube ilk kez 24 Ekim 2026'da (commit `a100308`), son olarak 16 Aralık 2026'da (commit `ba71859` + S2245 işareti) ölçüldü.

## 1. SonarQube

**Sürüm:** SonarQube Community Build 26.10, sonar-scanner CLI 8.2.

**Kurulum.** Şartname taslağında SonarQube için Java 17 öngörülmüştü. 26.x sürümü Java 21 istiyor; makinede Java 8 olduğu ve Docker bulunmadığı için taşınabilir (zip) kurulum yapıldı. Sistemdeki Java 8'e dokunulmadı.

| Bileşen | Konum |
|---|---|
| Temurin JDK 21 | `%USERPROFILE%\tools\jdk-21.0.13.1+2` |
| SonarQube | `%USERPROFILE%\tools\sonarqube-26.10.0.133078` |
| sonar-scanner (kendi JRE'siyle) | `%USERPROFILE%\tools\sonar-scanner-8.2.0.6438-windows-x64` |

**Sunucuyu başlatma** (PowerShell):

```powershell
$env:SONAR_JAVA_PATH = "$env:USERPROFILE\tools\jdk-21.0.13.1+2\bin\java.exe"
& "$env:USERPROFILE\tools\sonarqube-26.10.0.133078\bin\windows-x86-64\StartSonar.bat"
```

Birkaç dakika sonra http://localhost:9000 açılır. İlk girişte `admin / admin` sorulur ve şifre değiştirilir. Tarama için **My Account → Security** sayfasından bir token üretilir.

**Tarama:** `.\scripts\kalite_raporu.ps1 -Token <token>`. Ayarlar `sonar-project.properties` dosyasında; kapsam raporu `coverage.xml` üzerinden okunur.

**Sonuç:**

| Ölçüt | 24 Ekim (`a100308`) | 16 Aralık (`ba71859`) |
|---|---|---|
| Quality Gate | Geçti (Sonar way) | Geçti (Sonar way) |
| Bug | 0 | 0 |
| Güvenlik açığı | 0 | 0 (ilk taramada 1, yanlış pozitif; aşağıda) |
| Security hotspot | 0 | 0 |
| Code smell | 0 | 0 |
| Tekrar eden satır | %0,0 | %0,0 |
| Test kapsamı | %93,1 | %88,5 |
| Güvenilirlik / Güvenlik / Bakım notu | A / A / A | A / A / A |
| Kod satırı (ncloc) | 646 | 3111 |
| Cognitive complexity (toplam) | 69 | 740 |

16 Aralık'taki ilk taramada tek bulgu `python:S2245` ("bu sözde rastgele sayı üretecinin güvenli olduğundan emin olun", `app/models/mutation.py`, `select`) idi. Burada `random.Random(seed)` bilerek kullanılıyor: amaç mutant alt kümesini tekrarlanabilir seçmek, güvenlik değil. Satır gerekçesiyle `# NOSONAR` olarak işaretlendi ve tarama yenilendi; işaret sunucuda değil kodda durduğu için temiz bir kurulumda da aynı sonuç çıkar.

`kalite_raporu.ps1` artık sonar-scanner'ın stderr çıktısını hata saymıyor (PowerShell 5.1 bunu yapıp taramayı yarıda kesiyordu); başarı çıkış koduna göre değerlendiriliyor.

Ekran görüntüsü: `docs/screenshots/sonarqube_genel.png` (24 Ekim), `docs/screenshots/sonarqube_guncel.png` (16 Aralık)

## 2. Source Monitor

Source Monitor (Campwood Software) **Python'u desteklemiyor**. Desteklediği diller C++, C, C#, VB.NET, Java, Delphi, Visual Basic 6 ve HTML. Üreticinin sitesine (campwoodsw.com) 24 Ekim 2026'da erişilemedi; bulunan tek kurulum dosyası üçüncü taraf bir sitedeydi ve güvenlik nedeniyle kullanılmadı.

Şartnamenin risk tablosunda öngörüldüğü gibi, aynı türde metrikleri (satır sayısı, cyclomatic complexity, fonksiyon sayısı ve uzunluğu) Python için üreten **lizard** kullanıldı. radon ile hesaplanan uygulama içi metrikler (US2) de bu raporu tamamlar.

**lizard sonucu, 24 Ekim 2026** (`python -m lizard app`; güncel ölçüm aşağıda):

| Ölçüt | Değer |
|---|---|
| Analiz edilen dosya | 11 |
| Fonksiyon | 37 |
| Toplam NLOC | 468 |
| Ortalama NLOC / fonksiyon | 8,8 |
| Ortalama CCN | 2,9 |
| Eşik aşımı (CCN > 15) | 0 |

## 3. Test kapsamı (coverage.py)

`python -m coverage run --source=app -m pytest` ile 152 test, **%89 satır kapsamı** (20 Aralık 2026, `main` commit `9485b73`; 27 Kasım'da 119 testle de %89 idi). 24 Ekim'deki %93 yalnızca ilk 14 testin ölçümüydü.

Kapsamı düşük dosyalar: `app/main.py` %0 (giriş noktası), `app/models/rl/sandbox_worker.py` %19 (ayrı süreçte çalışıyor, coverage bu süreci görmüyor), `app/controllers/evaluation_controller.py` %65, `app/controllers/training_controller.py` %68, `app/models/rl/inputs.py` %82, `app/views/main_window.py` %87. Diğer tüm dosyalar %89 ve üzeri.

## 4. Güncel lizard ölçümü (20 Aralık 2026, `main` commit `9485b73`)

Tam çıktı: `docs/lizard_raporu.txt` (`python -m lizard app`).

| Ölçüt | 24 Ekim | 25 Kasım | 20 Aralık |
|---|---|---|---|
| Analiz edilen dosya | 11 | 25 | 28 |
| Fonksiyon | 37 | 210 | 240 |
| Toplam NLOC | 468 | 2724 | 3118 |
| Ortalama NLOC / fonksiyon | 8,8 | 10,0 | 10,1 |
| Ortalama CCN | 2,9 | 4,0 | 4,1 |
| Eşik aşımı (CCN > 15) | 0 | 6 fonksiyon (%3) | **7 fonksiyon** (%3) |

Eşiği aşanlar (hepsi Kişi A'nın kodunda): `mutation.py::_points` (CCN 31), `inputs.py::_kind_from_annotation` (25), `env.py::_condition_kinds` (25), `make_value` (22), `_unsafe_functions` (20), `_literals` (18), `analyze` (18). `_condition_kinds` 8 Aralık'ta eklenen deneysel dal koşulu özelliklerinden geliyor (varsayılan kapalı). 25 Kasım'a göre artış (+30 fonksiyon, +394 NLOC) bu özellikle açık dosya / proje modundan geliyor. Hepsi çok dallı `ast` düğüm ayrıştırıcıları; bölünürse okunurluk artar, ama davranışları testlerle kapsandığından (`mutation.py` %99) feature freeze sonrasına bırakıldı; final raporda bilinen bakım borcu olarak yazıldı.

## 5. Yapılacaklar (#27)
- [x] SonarQube taramasını yenilemek (16 Aralık, `.\scripts\kalite_raporu.ps1 -Token <token>`); ekran görüntüsü `docs/screenshots/sonarqube_guncel.png`.
- [x] lizard çıktısının terminal ekran görüntüsünü `docs/screenshots/lizard.png` olarak eklemek (Source Monitor yerine; 20 Aralık, `python -m lizard app -C 15 -w`).
