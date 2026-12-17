# Reinforcement Learning ile Otomatik Test Case Hazırlama

**Yazılım Sınama dersi proje raporu**
**Ekip:** Kişi A: Okan VAROL, 242802054 (RL, ölçüm, deneyler) · Kişi B: *TODO: ad, soyad, numara* (metrik, arayüz, kalite, dokümantasyon)
**Teslim tarihi:** 17 Aralık 2026 · **Kod:** https://github.com/miratyldrm/yazilim_sinama

> Bu metin taslaktır. `TODO` ile işaretli yerler (ekran görüntüsü, isimler, gerçek deney verisi) teslimden önce doldurulacak.

---

## Özet
Bu projede Python kaynak kodu için pekiştirmeli öğrenme (RL) ile birim testi üreten ve üretilen testlerin kalitesini
ölçen bir PySide6 masaüstü uygulaması geliştirdik. Uygulama; çağrı grafiği çıkarır (US1), 10'dan fazla kod metriği
hesaplar (US2), DQN ajanıyla test üretir ve satır/dal kapsamını raporlar (US3, US4), mutation score, test süresi ve
derleme oranını ölçer (US5) ve dört veri seti üzerinde toplu deney yapar (US6). Proje 152 otomatik testle (26'sı white box) doğrulanmış,
SonarQube ve lizard ile ölçülmüş ve PyInstaller ile `.exe` olarak paketlenmiştir.

**Ana bulgu:** Ajan geçerli, derlenen ve geçen testler üretiyor ve yalnızca import'a göre kapsamı belirgin artırıyor
(TestGenEval test setinde satır +8,1 puan, dal +9,5 puan). Ancak **DQN, rastgele girdi seçen baseline'ı geçemedi**:
TestGenEval'de ikisi de %32,0 satır kapsamına ulaştı, HumanEval dış testinde DQN %92,9 ile rastgelenin (%93,5) biraz altında kaldı.
Bu sonucun nedenlerini ve sınırlarını Bölüm 6'da tartışıyoruz.

## 1. Giriş

### 1.1 Problem
Birim testi yazmak zaman alır ve kapsam hedeflerine ulaşmak için çoğu zaman tekrarlı iş gerektirir. Amacımız, bir
fonksiyon için hangi girdilerle test yazılacağını bir RL ajanına öğretmek ve ürettiği testleri yazılım sınama
ölçütleriyle (kapsam, mutation score) değerlendirmekti.

### 1.2 Hedefler
Şartnamedeki altı kullanıcı hikâyesi (US1–US6, bkz. `docs/sartname.md`):

| Kod | Gereksinim |
|---|---|
| US1 | Çağrı grafiğini çıkarıp görselleştirme |
| US2 | En az 10 kod metriği |
| US3 | RL ile test üretimi, kapsam, rastgele baseline ile karşılaştırma |
| US4 | Satır/dal kapsamı ve test sayısı gösterimi |
| US5 | Mutation score, test süresi, derleme oranı |
| US6 | Dört veri seti üzerinde toplu test |

### 1.3 Veri setleri

| Veri seti | Rol | Örnek | Not |
|---|---|---|---|
| TestGenEvalLite | geliştirme | 175 | ödül ayarı |
| TestGenEval | ana deney | 1420 | gerçek açık kaynak depolarından modüller |
| HumanEval | dış test | 164 | tek fonksiyonluk bağımsız problemler |
| 67_Python_Code_Small | dış test | – | herkese açık bir kaynağı bulunamadı, **bu veri setiyle deney yapılmadı** |

## 2. Sistem Tasarımı

### 2.1 Mimari
MVC yapısı: `models/` (iş mantığı), `views/` (PySide6 ekranları), `controllers/` (view–model bağlantısı ve QThread işçileri),
`core/` (Singleton `ConfigManager` ve `Logger`). Uzun işlemler (eğitim, karşılaştırma) QThread'de çalışır, arayüz donmaz.

```mermaid
flowchart LR
    subgraph V["views (PySide6)"]
        KV[Kaynak Kod] --- GV[Çağrı Grafiği] --- MV[Metrikler]
        TV[RL Eğitimi] --- RV[Sonuçlar] --- EV[Deney Raporu]
    end
    subgraph C["controllers"]
        AC[AnalysisController]
        TC["TrainingController<br/>(QThread)"]
        ECt["EvaluationController<br/>(QThread)"]
    end
    subgraph M["models"]
        CG[call_graph] & MET[metrics]
        subgraph RL["rl"]
            ENV[TestGenEnv] --> SB["Sandbox<br/>(alt süreç, coverage API)"]
            ENV --> IN[inputs: girdi stratejileri]
            ENV --> RW[reward]
            AG["agent: DQN<br/>(Stable-Baselines3)"] --> ENV
        end
        TR["TestRunner<br/>(alt süreç: pytest + coverage.py)"] --> MU[mutation]
        DL[data_loader] & ER[experiment_report]
    end
    CORE["core: ConfigManager, Logger<br/>(Singleton)"]
    KV & GV & MV --> AC --> CG & MET
    TV --> TC --> AG
    RV --> ECt --> AG
    AG -- "üretilen testler" --> TR
    EV --> ER
    ER -. "CSV" .- EXP["scripts/experiments.py"]
    EXP --> AG
    M -.-> CORE
```

Akış: ajan her adımda bir girdi stratejisi seçer, ortam hedef fonksiyonu sandbox'ta çağırır ve kapsam artışını ödül olarak döndürür. Bölüm sonunda biriken testler pytest dosyasına yazılır ve raporlanan değerler (kapsam, mutation, süre, derleme) `TestRunner` ile ayrı süreçte ölçülür.

### 2.2 Kullanılan teknolojiler
PySide6 + qt-material (arayüz), `ast` ve networkx (çağrı grafiği), radon (metrikler), pytest + coverage.py (ölçüm),
kendi `ast` tabanlı mutation modülümüz, Gymnasium + Stable-Baselines3 (DQN) + PyTorch (RL), matplotlib (grafikler),
pytest-qt (arayüz testleri), PyInstaller (paketleme).

### 2.3 Tasarım kararları
- **Mutation:** mutmut Windows'ta çalışmıyor (fork kullanır), cosmic-ray her ölçüm için oturum veritabanı ister. Bu yüzden
  mutmut'un temel operatörleri `ast` ile uygulandı; mutantlar ayrı pytest süreçlerinde paralel çalışır.
- **Sandbox:** TestRunner ölçümü ~0,85 sn sürer, RL adımı için çok pahalıdır. Test edilen modül kalıcı bir alt süreçte yüklenir,
  her çağrı coverage API'si ile ~0,2–4 ms'de ölçülür. Sonsuz döngüde süreç öldürülür ve yeniden başlatılır.
- **Singleton:** `ConfigManager` (tek ayar kaynağı, thread-safe) ve `Logger`.

## 3. Gerçekleştirilen Özellikler

### 3.1 Çağrı grafiği (US1) ve metrikler (US2)
`ast` ile fonksiyonlar düğüm, çağrılar yönlü kenar olarak çıkarılır; sınıf metotları ve özyineleme desteklenir, özyinelemeli
düğümler vurgulanır, harici çağrılar (print, len…) isteğe bağlı gösterilir. radon ile LOC, LLOC, SLOC, yorum, boş satır,
CC (toplam/ortalama/maks.), MI ve Halstead metrikleri hesaplanır.

![Kaynak Kod ekranı](screenshots/kaynak_kod.png)

![Çağrı Grafiği ekranı](screenshots/cagri_grafigi.png)

![Metrikler ekranı](screenshots/metrikler.png)

### 3.2 RL ile test üretimi (US3)
**Ortam (`TestGenEnv`, Gymnasium).** Bir bölüm, bir kod örneği için test paketi oluşturmaktır.
- *Eylem (11 ayrık):* ajan değer değil **girdi stratejisi** seçer (`zero`, `one`, `small`, `negative`, `large`, `doctest`,
  `literal`, `boundary`, `special`, `mixed`, `mutate`); gerçek değer parametrenin türüne göre üretilir.
- *Gözlem (48 değer):* satır/dal kapsamı, kalan adım, son adımın sonucu, hedef fonksiyonun parametre türleri, koddaki sabit
  sayısı, strateji başına kullanım ve başarı oranı. Kod metni gözlemde yoktur; ajan görmediği kodlarda da çalışabilir.
- *Adım:* seçilen girdiyle fonksiyon çağrılır; yeni satır veya dal kapsıyorsa dönüş değeriyle birlikte regresyon testi olarak
  pakete eklenir (`assert f(2) == 4`, `pytest.raises`).
- *Ödül:* Δsatır kapsamı + Δdal kapsamı − adım maliyeti; ödül ayarı `scripts/reward_tuning.py` ile TestGenEvalLite'ta yapıldı.
- *Bitiş:* tam kapsam, 20 adım veya art arda 8 kazançsız adım.

**Ajan:** Stable-Baselines3 DQN (net 64×64, 20 000 adım, öğrenme oranı 5e-4). Eğitim ekranından canlı ödül ve kapsam
grafiğiyle izlenebilir.

**Baseline:** Aynı ortamda, aynı seed ile eylemleri rastgele seçen politika.

![RL Eğitimi ekranı](screenshots/rl_egitimi.png)

### 3.3 Ölçüm (US4, US5)
`TestRunner` kaynak ve testleri geçici klasöre yazar, `coverage run --branch -m pytest` ile ayrı süreçte çalıştırır ve şunları verir:
satır/dal kapsamı, fonksiyon bazlı kapsam, test sonuçları (JUnit), süre, derleme durumu. Mutation score =
(öldürülen + zaman aşımı) / toplam mutant; çalıştırma başına en çok 30 mutant, seed'li ve tekrarlanabilir seçim; kapsanmayan
satırlardaki mutantlar çalıştırılmadan "hayatta" sayılır. Toplu ölçümde `aggregate` derleme oranını, geçme oranını ve ortalamaları verir.

![Sonuçlar ekranı: RL ve rastgele karşılaştırması (HumanEval, 10 örnek)](screenshots/sonuclar.png)

### 3.4 Toplu deneyler (US6)
`scripts/experiments.py` TestGenEval'in çalıştırılabilir alt kümesinde 3 seed × 20 000 adımlık DQN eğitir, aynı seed ile
RL ve rastgele üretimi test setinde ölçer. Sonuçlar CSV olarak kaydedilir ve uygulamadaki "Deney Raporu" ekranında gösterilir.

![Deney Raporu ekranı: TestGenEval test seti](screenshots/deney_raporu.png)

![Deney Raporu ekranı: HumanEval dış testi](screenshots/deney_raporu_humaneval.png)

## 4. Deneyler ve Sonuçlar

### 4.1 Deney düzeneği
- **TestGenEval:** 1420 örneğin 101'i çalıştırılabilir (aşağıda). Geliştirme (eğitim) 28 örnek, **test 73 örnek (eğitimde hiç görülmedi)**.
  3 seed. Ölçüm: pytest + coverage.py + mutation (en çok 30 mutant).
- **HumanEval (dış test):** TestGenEval'de eğitilen aynı 3 ajan, yeniden eğitilmeden 163 problemde aynı düzenle
  (import, rastgele, DQN; aynı seed'ler, mutation) ölçüldü (`scripts/experiments.py --external HumanEval`).
- Yalnızca import: testsiz taban çizgisi (modülü import edince kapsanan satırlar).

| TestGenEval elenme nedeni | Örnek |
|---|---|
| çağrılabilir modül fonksiyonu yok (yalnızca sınıf) | 412 |
| django kurulu değil | 259 |
| göreli import | 139 |
| scipy / pvlib / docutils / pydicom / astroid… kurulu değil | 100 / 57 / 49 / 49 / 22 … |
| sympy sürüm uyumsuzluğu | 33 |

### 4.2 TestGenEval sonuçları (73 test örneği, 3 seed)

| Politika | Derleme | Geçen test | Satır | Dal | Mutation | Test/örnek |
|---|---|---|---|---|---|---|
| yalnızca import | 100% | – | 23,9% | 0,6% | – | 0 |
| rastgele | 100% | 100% | 32,0% ± 0,08 | 10,2% ± 0,16 | 4,3% ± 0,35 | 3,4 |
| DQN | 100% | 100% | 32,0% ± 0,30 | 10,0% ± 0,36 | 4,3% ± 0,29 | 3,2 |

Örnek × seed bazında DQN 20 durumda önde, 43 durumda geride, 156 durumda eşit. DQN aynı kapsama biraz daha az adımda (12,9 / 13,4) ulaşıyor.

Tablo `docs/results/TestGenEval_summary.csv` ile karşılaştırıldı (satır 32,04 / 32,01, dal 10,17 / 9,99, mutation 4,26 / 4,33).
Depo bazında satır kapsamı (import → rastgele / DQN): django 31,2 → 49,6 / 49,6; pytest 35,6 → 38,3 / 38,2;
sympy 20,8 → 29,6 / 29,6; matplotlib 20,2 → 26,8 / 26,7; sphinx 17,3 → 22,1 / 22,1; astropy 18,4 → 23,2 / 23,3;
seaborn 23,3 → 35,0 / 31,7. İki politika arasındaki fark seaborn dışında 0,1 puanı geçmiyor; seaborn'daki −3,3 puan
tek bir örneğe ait.

### 4.3 HumanEval dış testi (163 örnek, 3 seed)

164 problemin 163'ü kullanıldı (`humaneval_160` `eval` kullandığı için çağrılmıyor). Sonuçlar
`docs/results/HumanEval_summary.csv` içinde ve Deney Raporu ekranında da seçilebiliyor.

| Politika | Derleme | Geçen test | Satır | Dal | Mutation | Tam kapsanan | Test/örnek |
|---|---|---|---|---|---|---|---|
| yalnızca import | 100% | – | 24,6% | 0,0% | – | 0 | 0 |
| rastgele | 100% | 100% | 93,5% ± 0,50 | 84,6% ± 0,65 | 64,0% ± 0,97 | 131 | 1,6 |
| DQN | 100% | 100% | 92,9% ± 0,53 | 83,3% ± 1,67 | 65,7% ± 1,42 | 128,7 | 1,5 |

Örnek × seed bazında DQN 32 durumda önde, 41 durumda geride, 416 durumda eşit. Hiç test çıkarılmadı, zaman aşımı yok.
Küçük fonksiyonlarda üretilen testler kodun neredeyse tamamını çalıştırdığı için mutation score TestGenEval'deki %4,3'e
göre çok yüksek; DQN'in buradaki 1,7 puanlık üstünlüğü seed'ler arası sapmanın biraz üstünde ama satır kapsamındaki
0,6 puanlık geride kalışla birlikte düşünülünce iki politika pratikte eşit.

Geliştirme setinde (TestGenEvalLite, 18 örnek, Hafta 7, tek seed) DQN %33,7, rastgele %33,1 satır kapsamına ulaşmıştı.

### 4.5 Gerçek bir proje: Ödev 3 (labirent oyunu)
Veri setleri dışında, ders kapsamında yazdığımız pygame tabanlı labirent oyunu (17 dosya, ~2200 satır; modüller birbirini `from src.maze import …`, `import config` ile import ediyor) eğitimsiz olarak aynı düzende ölçüldü: `experiments.py --project "../sınama ödev 3 labirent"` (3 seed, mutation açık; `docs/results/Odev3_Labirent_*`). Dosyalar kendi proje kökleri import yoluna eklenerek yüklenir (Sonuçlar ekranındaki "Açık dosya" ve "Dosyanın projesi" seçenekleriyle aynı yol).

- 14 kaynak dosyanın 10'unda test üretildi; 4'ünde (`config`, iki `__init__`, `network_client`) modül düzeyi fonksiyon yok.
- Ortalama satır kapsamı: import %28,7 → rastgele %39,1 ± 0,7 → DQN %39,2 ± 0,3; dal %9,2 / %9,4; mutation %10,2 / %9,5. Üretilen testlerin hepsi derleniyor ve geçiyor; zamana bağlı bir test (`build_single_record`, `datetime.now`) yeniden çalıştırmada geçmediği için çıkarıldı.
- `src` paketinde (789 satır) testlerin kapsadığı satır: yalnızca import %22,2, RL %32,6, projenin kendi 3 elle yazılmış testi %23,1.

| Modül | Satır | Import | Rastgele | DQN | Projenin kendi testleri |
|---|---|---|---|---|---|
| `src/maze.py` | 112 | %23 | %51 | %55 | %93 |
| `src/protocol.py` | 67 | %34 | %58 | %58 | %0 |
| `src/game.py` | 73 | %38 | %51 | %49 | %55 |
| `src/computer_player.py` | 32 | %31 | %38 | %38 | %90 |
| `main.py`, `src/ui/menu.py`, `src/ui/renderer.py`, `src/network_server.py` | 992 | %10–19 | %19–21 | %19–21 | %0 (`main.py` ölçülmedi) |

İyi yanı: hiç testi olmayan saf fonksiyonlara (`protocol` mesaj kodlama/çözme, `generate_grid_prim`, boyut doğrulaması) dakikalar içinde geçen regresyon testleri üretildi. Kötü yanı: oyunun çoğu nesne (`Maze`, `Game`, pygame yüzeyi) alan fonksiyonlardan oluşuyor; ajan bunlara int/str/list verdiği için testler yalnızca `AttributeError` bekliyor ve davranışı sınamıyor. Hedef seçimi en çok eksik satırı olan fonksiyonu öne aldığından `main.py`'deki küçük saf yardımcılar (`parse_port`, `format_moves`) bütçe içinde hiç denenmedi. DQN burada da rastgeleden ayrışmıyor.

### 4.4 Yorum
1. **Üretilen testlerin kalitesi:** Tüm testler derleniyor ve geçiyor (yeniden çalıştırmada geçmeyen 7 test 438 üretimden çıkarıldı). Kapsam yalnızca import'a göre belirgin artıyor.
2. **RL baseline'ı geçemedi.** TestGenEval'de fark yok (%32,0 / %32,0); Lite'ta 0,6 puan önde (gürültü düzeyi); görmediği HumanEval'de 0,6 puan geride (3 seed, sapma ±0,5).
3. **Mutation score düşük (%4,3).** Üretilen testler regresyon testidir (dönüş değerini sabitler) ve modüllerin yalnızca küçük bir kısmını çalıştırır; rastgele seçilen 30 mutantın çoğu hiç çalıştırılmayan satırlardadır.
4. **Mutation maliyeti:** Büyük modüllerde örnek başına ortalama 45 sn; deney süresinin neredeyse tamamı mutation (~6,5 saat).

## 5. Kalite Güvencesi

### 5.1 Testler
152 otomatik test (pytest + pytest-qt): TestRunner, mutation, RL ortamı ve ödülü, çağrı grafiği, metrikler, tüm ekranlar.
Arayüz testleri `QT_QPA_PLATFORM=offscreen` ile çalışır.
- **Black box:** STD dokümanı (`docs/std_test_dokumani.md`) 10 test case'i gereksinimlere eşler (şartname en az 5 ister).
- **White box** (`tests/test_white_box.py`, `docs/white_box_testler.md`, şartname en az 3 ister): 4 birim, 26 test case.
  Test case'ler kaynak koddaki karar noktalarından türetildi (dal kapsamı ve temel yol testi); her birimde
  yalnızca bu testlerle %100 dal kapsamına ulaşılıyor.

| ID | Birim | Araç | Örnek yol |
|---|---|---|---|
| WB-1 | Ödül (`reward.Progress.gain`, `compute`) | pytest | eksik satır tabanı 0 iken sıfıra bölme yok; `count` kazancı 1,0'da kesilir |
| WB-2 | Ortam adımı (`TestGenEnv.step`) | pytest | tam kapsam ve adım sınırı aynı adımda: bölüm "kesildi" değil "bitti" sayılır |
| WB-3 | RL eğitim ekranı (`TrainingView`) | pytest-qt | veri seti yokken başlat sinyali gönderilmez (`qtbot.assertNotEmitted`) |
| WB-4 | Deney raporu hükmü (`verdict`) | pytest | fark seed'ler arası sapmanın içindeyse "anlamlı fark yok" |

### 5.2 Statik analiz
- **SonarQube** (Community Build 26.10, Java 21): 16 Aralık ölçümünde (3111 kod satırı) Quality Gate geçti; 0 bug, 0 güvenlik açığı, 0 security hotspot, 0 code smell, %0 tekrar, %88,5 kapsam, A/A/A notları. İlk taramadaki tek bulgu (S2245, `mutation.select` içinde tohumlu `random.Random`) yanlış pozitifti: RNG güvenlik için değil tekrarlanabilir örnekleme için kullanılıyor, kodda gerekçesiyle işaretlendi. Ekran görüntüsü: `docs/screenshots/sonarqube_guncel.png`.
- **Source Monitor** Python'u desteklemiyor (C++, C#, Java vb. destekler); aynı türde metrikler için **lizard** kullandık. 16 Aralık: 25 dosya, 210 fonksiyon, 2724 NLOC, ortalama CCN 4,0; CCN > 15 olan 6 fonksiyon (`mutation._points` 31, `inputs._kind_from_annotation` 25 vb.), bilinen bakım borcu.
- **coverage.py:** %89 satır kapsamı. Düşük dosyalar: `main.py` (giriş noktası), `sandbox_worker.py` (ayrı süreçte çalıştığı için coverage görmüyor).

## 6. Tartışma: RL neden baseline'ı geçemedi?
Bu bölüm raporun en önemli bölümüdür, çünkü sonuç beklentimizin aksine çıktı. Olası nedenler (hepsi doğrulanmış değil, yorumdur):

1. **Eylem uzayı kapsamı belirlemiyor.** Ajan yalnızca girdi *stratejisi* seçer; hedef fonksiyonu ortam seçer (en çok eksik satırı olan). Küçük fonksiyonlarda (HumanEval) birkaç farklı girdi zaten tüm dalları kapsıyor, bu yüzden stratejiyi iyi seçmek ek kazanç sağlamıyor.
2. **Kapsamı sınırlayan şey strateji değil, yapı.** Ortam yalnızca modül düzeyi fonksiyonları çağırıyor, sınıf metotları hedef değil; yalnızca sınıf içeren 412 örnek hiç kullanılamadı. Kullanılan 73 test örneğinde kapsanmayan satırların nerede olduğu ölçüldü (`scripts/coverage_gaps.py`, seed 0, `docs/results/TestGenEval_gaps.csv`):

   | Satırın yeri | Satır | Kapsam (DQN / rastgele) | Kapsanmayanların payı |
   |---|---|---|---|
   | sınıf gövdesi (metotlar) | 22 306 | %22,3 / %22,4 | **%68,5** |
   | hedef fonksiyon (ajanın çağırdığı) | 5 917 | %24,0 / %24,5 | %17,8 |
   | hedef dışı fonksiyon (`_` ile başlayan, güvenli olmayan) | 3 886 | %11,3 / %11,9 | %13,6 |
   | modül seviyesi | 1 329 | %97,6 / %97,6 | %0,1 |

   Kapsanmayan satırların üçte ikisi ajanın hiç ulaşamadığı sınıf metotlarında; girdi stratejisi bunları etkileyemez. Ajanın gerçekten etkileyebildiği hedef fonksiyonların da yalnızca dörtte biri kapsanıyor: sympy/django fonksiyonları ifade ve nesne bekliyor, int/str/list girdileri erken bir tür kontrolünde ya da istisnada kalıyor. İki politika her kategoride 0,6 puan içinde. (Bu tablo satırları örnekler üzerinden toplar; Bölüm 4.2'deki %32,0 ise örnek başına kapsamın ortalamasıdır, küçük modüller orada daha çok ağırlık taşır.)
3. **Küçük ve farklı eğitim seti.** Ajan yalnızca 28 geliştirme örneğinde eğitildi ve notlara göre sympy modüllerinde öğrendiği strateji sırası küçük fonksiyonlara taşınmadı; öğrendiği strateji sırası küçük HumanEval fonksiyonlarına taşınmıyor (genelleme yok).
4. **Rastgele baseline zaten güçlü.** 11 stratejinin çoğu faydalı olduğu için rastgele seçim de hızla yüksek kapsama ulaşıyor; öğrenilecek marjin dar.

**Denenen iyileştirme: dal koşulu özellikleri (Hafta 9, olumsuz sonuç).** Neden 1 ve 3'e karşı gözleme kod bilgisi eklendi: hedef fonksiyonda henüz kapsanmamış dalların koşul türleri (sabitle karşılaştırma, sıfır/negatif, string, `len`, tür kontrolü, `in`, `None`, doğruluk, mod, döngü; `env.BRANCH_FEATURES`, 11 ek değer). Ajanlar aynı düzende yeniden eğitildi (`experiments.py --branch-features --tag dal --no-mutation`, 3 seed) ve aynı çalıştırmadaki rastgele ile karşılaştırıldı:

   | Satır kapsamı | Rastgele | DQN (dal özellikli) | Ana deneydeki DQN |
   |---|---|---|---|
   | TestGenEval (73 örnek) | %32,0 ± 0,09 | %31,8 ± 0,11 | %32,0 ± 0,30 |
   | HumanEval (163 örnek, eğitimsiz) | %93,5 ± 0,50 | %90,6 ± 0,94 | %92,9 ± 0,53 |

   TestGenEval'de fark yok; HumanEval'de ajan rastgeleden 2,9 puan (dal kapsamında 6,4 puan) geride ve tam kapsanan örnek 131'den 117'ye düştü. Ek özellikler 28 örneklik eğitim setine daha çok uyum sağladı ve genellemeyi bozdu. Bu, Neden 3'ü (eğitim seti küçük) destekler. Seçenek kodda kalmıştır (`rl.branch_features`, varsayılan kapalı); ana sonuçlar ve uygulamadaki model değişmemiştir. CSV'ler: `docs/results/ablation/`.

Şartnamede "RL yakınsamıyor" riski öngörülmüş ve önlem olarak rastgele baseline ile karşılaştırmanın raporlanması planlanmıştı; sonuç bu şekilde raporlanmıştır.

**Gelecek çalışma:** sınıf ve metot desteği (en büyük kazanç beklenen yer), hedef fonksiyon seçimini ajana bırakma, modüldeki sınıf ve nesneleri girdi olarak kullanma, daha büyük ve çeşitli eğitim seti, mutation score'u doğrudan ödüle katma, yalnızca regresyon değil oracle'a dayalı doğru-yanlış değerlendirmesi.

## 7. Sınırlar
- TestGenEval'de 1420 örneğin yalnızca 101'i çalıştırılabildi (çoğu sınıf içeren modül veya eksik paket).
- 67_Python_Code_Small veri seti bulunamadığı için dört veri setinden üçüyle deney yapıldı (US6 kısmen karşılandı).
- Test edilen kod üçüncü taraf paket kullanıyorsa ve paket kurulu değilse üretim başarısız olur; `.exe` içinde yalnızca standart kütüphane ve paketlenen kütüphaneler vardır.
- Nesne parametreli fonksiyonlar (ör. pygame yüzeyi, oyun nesnesi alanlar) anlamlı biçimde sınanamaz; ajan yalnızca int/str/list/dict gibi değerler üretir (Bölüm 4.5).
- Üretilen testler regresyon testidir; hatalı bir kodun mevcut davranışını da "doğru" kabul eder.
- Mutation en çok 30 mutantla sınırlıdır; skor örneklemeye bağlıdır.
- Güvenlik: sandbox yalnızca ad taramasıyla tehlikeli fonksiyonları (os, subprocess, open…) çağırmaktan kaçınır, tam yalıtım değildir.
- `.exe` yaklaşık 700 MB'tır (torch).

## 8. Proje Yönetimi
- **Süreç:** 30 GitHub issue, GitHub Projects panosu (Backlog / To Do / In Progress / Review / Done), özellik dalları ve pull request'lerle çalışıldı (`#31`–`#40`).
- **Takvim:** Hafta 1–2 kurulum ve iskelet, Hafta 3–5 ölçüm altyapısı ve arayüz, Hafta 6–7 RL, Hafta 8 deneyler, Hafta 9 dokümantasyon ve paketleme.
- **İş bölümü:** Kişi A RL, TestRunner, mutation, deneyler; Kişi B çağrı grafiği, metrikler, arayüz, kalite araçları, STD, şartname, rapor.
- **Planlanan ve gerçekleşen** (`Haftalik_Is_Dagilimi.pdf`; gerçekleşen tarih, işin `main`'e giren ilk commit'i):

| Hafta (plan) | Kişi A planı | Gerçekleşen | Kişi B planı | Gerçekleşen |
|---|---|---|---|---|
| 1 (19–25 Eki) | ortam, 4 veri seti | 22 Eki | repo, Board, issue'lar, kalite araçları kontrolü, şartname taslağı | 22–24 Eki |
| 2 (26 Eki–1 Kas) | TestRunner iskeleti | 22 Eki | US1 çağrı grafiği | 22 Eki |
| 3 (2–8 Kas) | ConfigManager, Logger | 24 Eki | US2 metrikler, veri yükleyici, MVC | 22 Eki |
| 4 (9–15 Kas) | pytest + coverage.py | 24 Eki | ana pencere, metrik ve graf ekranları | 24 Eki |
| 5 (16–22 Kas) | mutation, süre, derleme oranı | 3 Kas | US4/US5 gösterimi | 19 Kas (Sonuçlar ekranı) |
| 6 (23–29 Kas) | Env, ilk DQN | 14 Kas | QThread, RL eğitim ekranı | 19 Kas |
| 7 (30 Kas–6 Ara) | ödül ayarı, RL ile cover rate | 14 Kas | baseline karşılaştırması, UI | 19 Kas, 30 Kas |
| 8 (7–10 Ara) | TestGenEval ana deneyleri | 24 Kas | dış test, rapor ekranı | 25 Kas (ekran); HumanEval dış testi 8 Ara (Kişi A) |
| 9 (11–16 Ara) | white box testler, sonuçların raporlanması | 8 Ara | STD, kalite raporları, şartname | 25 Kas |
| Teslim | final rapor, sunum, demo | taslak 26 Kas | `.exe` | 25 Kas |

  İşlerin çoğu plandan 1–3 hafta önce bitti; ilk dört haftanın altyapısı ilk iki haftada kuruldu. Plandan sapmalar: 67_Python_Code_Small dış testi yapılamadı (veri bulunamadı); HumanEval dış testi Kişi B'nin ekranı hazır olduktan sonra Kişi A tarafından ana deneyle aynı düzende yapıldı; Source Monitor yerine lizard kullanıldı.

## 9. Sonuç
Uçtan uca çalışan bir sistem geliştirdik: kod analizi, RL ile test üretimi, çok yönlü ölçüm ve toplu deney, hepsi arayüzden ve paketlenmiş `.exe` olarak kullanılabiliyor. Deneyler, bu problemde basit bir DQN ajanının girdi stratejisi seçerek rastgele baseline'ı geçemediğini gösterdi; bu, sistemin başarısız olduğu anlamına gelmez, çünkü ürettiği testler derleniyor, geçiyor ve kapsamı anlamlı biçimde artırıyor. Sonucun bu denli dürüst ölçülebilmesi, ölçüm altyapısının (TestRunner, mutation, baseline) iyi çalıştığını da gösterir.

## Ekler
- **Ek A — Çalıştırma:** `docs/exe_paketleme.md`, `README.md`
- **Ek B — Şartname:** `docs/sartname.md`
- **Ek C — STD:** `docs/std_test_dokumani.md`
- **Ek D — Kalite raporları:** `docs/kalite_araclari.md`, `docs/lizard_raporu.txt`, `docs/screenshots/`
- **Ek E — Deney notları:** `docs/kisi_a_notlar.md`
