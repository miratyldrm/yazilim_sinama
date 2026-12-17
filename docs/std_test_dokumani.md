# Yazılım Test Dokümanı (STD)

**Proje:** Reinforcement Learning ile Otomatik Test Case Hazırlama
**Sürüm:** v0.1 (25 Kasım 2026) · **Hazırlayan:** Kişi B
**Test ortamı:** Windows 11, Python 3.11 (`.venv`), PySide6, pytest 
**Otomatik çalıştırma:** `QT_QPA_PLATFORM=offscreen .venv/Scripts/python -m pytest` → **152 test geçti** (8 Aralık 2026)

## 1. Amaç ve kapsam
Bu doküman, şartnamedeki fonksiyonel gereksinimlerin (US1–US6) hangi test case'leriyle doğrulandığını
gösterir. Her test case hem **elle** (uygulama üzerinden adımlarla) hem de **otomatik** (ilgili pytest
testiyle) çalıştırılabilir. Şartname en az 5 case ister; burada 10 case vardır.
Bu case'ler gereksinimden türetilmiş black box testlerdir; koddaki karar noktalarından türetilen
white box testler (WB-1…WB-4, 26 test) ayrıca `docs/white_box_testler.md` içindedir.

## 2. Test case özeti

| ID | Gereksinim | Başlık | Otomatik test | Sonuç |
|----|-----------|--------|---------------|-------|
| TC-01 | US1 | Çağrı grafiği çıkarımı | `tests/test_models.py::test_call_graph_edges` | Geçti |
| TC-02 | US1 | Grafiğin çizimi (özyineleme, dış çağrılar) | `tests/test_graph_plot.py` | Geçti |
| TC-03 | US2 | En az 10 metrik hesaplanır | `tests/test_models.py::test_metrics_at_least_10` | Geçti |
| TC-04 | US3 | RL ortamında kapsam artışı ödüllendirilir | `tests/test_rl_env.py::test_step_gain_adds_test_and_reward` | Geçti |
| TC-05 | US3 | RL ve rastgele üretim aynı örneklerde karşılaştırılır | `tests/test_results_ui.py::test_karsilastirma_arka_planda_calisir` | Geçti |
| TC-06 | US4 | Satır/dal kapsamı ve test sayısı ölçülür | `tests/test_test_runner.py::test_full_coverage`, `::test_partial_coverage_and_failure` | Geçti |
| TC-07 | US5 | Mutation score, test süresi, derleme oranı | `tests/test_mutation.py::test_strong_tests_kill_more`, `tests/test_mutation.py::test_aggregate_compile_rate`, `tests/test_test_runner.py::test_syntax_error_is_not_run` | Geçti |
| TC-08 | US6 | Deney raporu ekranı veri seti sonuçlarını gösterir | `tests/test_experiment_report.py::test_ekran_ozeti_gosterir` | Geçti |
| TC-09 | Hata yönetimi | Sözdizimi hatalı dosya uygulamayı çökertmez | `tests/test_views.py::test_syntax_error_shows_message` | Geçti |
| TC-10 | Hata yönetimi | Sonsuz döngülü test zaman aşımıyla durur | `tests/test_test_runner.py::test_timeout` | Geçti |

## 3. Ayrıntılı test case'ler

Elle çalıştırma için uygulamayı başlatın: `.venv\Scripts\python -m app.main`

### TC-01 · Çağrı grafiği çıkarımı (US1)
- **Ön koşul:** `tests/fixtures/humaneval_sample.py` mevcut.
- **Adımlar:** 1) "Dosya Aç" ile örnek dosyayı seç. 2) Menüden "Çağrı Grafiği" ekranına geç.
- **Beklenen:** Grafikte 8 fonksiyon düğümü görünür; `fib` özyinelemeli olarak işaretlenir (1 özyinelemeli
  fonksiyon); `Stats.mean` gibi sınıf metotları düğüm olarak yer alır; çağrılar yönlü kenardır.
- **Doğrulayan test:** `test_call_graph_edges`, `tests/test_views.py::test_open_file_fills_views`

### TC-02 · Grafiğin çizimi (US1)
- **Adımlar:** "Çağrı Grafiği" ekranında "Harici çağrıları göster" kutusunu işaretle.
- **Beklenen:** Her düğüm ve kenar çizilir, özyinelemeli düğüm vurgulanır, `print` gibi dış çağrılar
  ayrı düğüm olarak eklenir. Boş kaynakta ekran hata vermez.
- **Doğrulayan test:** `tests/test_graph_plot.py` (4 test), `tests/test_views.py::test_external_checkbox_redraws`

### TC-03 · Kod metrikleri (US2)
- **Adımlar:** Örnek dosyayı aç, "Metrikler" ekranına geç.
- **Beklenen:** En az 10 metrik listelenir (LOC, LLOC, SLOC, yorum, boş satır, CC, MI, Halstead…);
  LOC kartı 47 gösterir; fonksiyon tablosunda `fib` ve `Stats.mean` bulunur.
- **Doğrulayan test:** `test_metrics_at_least_10`, `tests/test_views.py::test_open_file_fills_views`

### TC-04 · RL ortamında ödül (US3)
- **Ön koşul:** Sandbox'a yüklenebilen bir örnek fonksiyon.
- **Adımlar:** Ortamı sıfırla, kapsamı artıran bir eylem (girdi stratejisi) uygula.
- **Beklenen:** Kapsam artışı pozitif ödül verir ve test listesine yeni test eklenir; aynı eylemin
  tekrarı "duplicate" sayılır, art arda kazançsız adımlarda bölüm kesilir, tam kapsamda bölüm biter.
- **Doğrulayan test:** `tests/test_rl_env.py` (`test_step_gain_adds_test_and_reward`,
  `test_repeat_is_duplicate_and_patience_truncates`, `test_full_coverage_terminates`)

### TC-05 · RL ve rastgele üretim karşılaştırması (US3)
- **Ön koşul:** `data/processed/HumanEval.jsonl` ve `runs/models/` altında eğitilmiş bir `.zip` model.
- **Adımlar:** "Sonuçlar" ekranında model ve veri setini seç, örnek sayısını gir, "Karşılaştır"a bas.
- **Beklenen:** Arayüz donmaz (iş QThread'de); tabloda RL (DQN) ve Rastgele satırları, kartlarda RL
  değerleri, grafikte karşılaştırma görünür. Model yoksa buton kapalıdır ve açıklama gösterilir.
- **Doğrulayan test:** `tests/test_results_ui.py` (4 test)
- **Not:** Ölçümlerde RL, rastgele üretimi geçemedi (bkz. `docs/kisi_a_notlar.md`); case yine geçer
  çünkü gereksinim karşılaştırmanın yapılmasıdır, RL'nin üstün gelmesi değil.

### TC-06 · Kapsam ve test sayısı (US4)
- **Adımlar:** Bir kaynak kod ve üretilmiş testleri `TestRunner` ile çalıştır.
- **Beklenen:** Satır ve dal kapsamı yüzde olarak, üretilen ve geçen test sayısı raporlanır. Tüm satırlar
  çalışınca kapsam %100, bir test başarısız olunca geçen test sayısı toplamdan küçük olur.
- **Doğrulayan test:** `tests/test_test_runner.py` (`test_full_coverage`,
  `test_partial_coverage_and_failure`, `test_per_test_results`, `test_missing_lines_and_branches`)

### TC-07 · Mutation score, süre ve derleme oranı (US5)
- **Adımlar:** Mutation açıkken güçlü ve zayıf test setleriyle çalıştır; "Sonuçlar" ekranında "Mutation
  score da ölç" kutusunu işaretle.
- **Beklenen:** Güçlü testler daha fazla mutant öldürür (örnekte güçlü set %90, zayıf set daha düşük);
  test süresi toplam süreden küçüktür; sözdizimi hatalı test derlenmemiş sayılır. 4 çalıştırmadan 2'si
  derlenmişse derleme oranı %50 çıkar. Mutation kapalıyken değer hesaplanmaz.
- **Doğrulayan test:** `tests/test_mutation.py` (`test_strong_tests_kill_more`,
  `test_aggregate_compile_rate`, `test_mutation_disabled_by_default`),
  `tests/test_test_runner.py::test_syntax_error_is_not_run`

### TC-08 · Deney raporu ekranı (US6)
- **Ön koşul:** `runs/experiments/` veya `docs/results/` altında `TestGenEval_summary.csv`.
- **Adımlar:** Menüden "Deney Raporu" ekranını aç.
- **Beklenen:** Import, rastgele ve RL satırları ± std ile tabloda görünür; kartlarda örnek ve seed sayısı
  yer alır; hüküm cümlesi farkın gürültü düzeyinde olup olmadığını söyler; dosya yoksa ne yapılacağını
  anlatan mesaj gösterilir, uygulama çökmez.
- **Doğrulayan test:** `tests/test_experiment_report.py` (7 test)

### TC-09 · Sözdizimi hatalı dosya (hata yönetimi)
- **Adımlar:** İçinde `def f(:` bulunan bir `.py` dosyasını aç.
- **Beklenen:** "sözdizimi" geçen bir hata penceresi çıkar, metrik tablosu boş kalır, uygulama çalışmaya
  devam eder.
- **Doğrulayan test:** `tests/test_views.py::test_syntax_error_shows_message`

### TC-10 · Zaman aşımı (hata yönetimi)
- **Adımlar:** Sonsuz döngü içeren bir test setini `TestRunner` ile çalıştır.
- **Beklenen:** Çalıştırma ayarlanan süre sonunda durdurulur ve zaman aşımı olarak işaretlenir; mutation
  sırasında sonsuz döngüye giren mutant da zaman aşımıyla elenir.
- **Doğrulayan test:** `tests/test_test_runner.py::test_timeout`,
  `tests/test_mutation.py::test_infinite_loop_mutant_times_out`

## 4. Sonuç
Otomatik testlerin tamamı (119) 27 Kasım 2026'da, white box testlerle birlikte 145 test 8 Aralık 2026'da, dal özelliği testleriyle 147, açık dosya / proje testleriyle 152 test aynı gün geçti. Elle çalıştırma sonuçları ve ekran görüntüleri
(`docs/screenshots/`) final raporda yer alacak; TC-05 ve TC-08 gerçek deney verisiyle de bir kez elle
doğrulanmalıdır.
