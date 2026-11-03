# Kişi A: Hafta 1–5 notları

## Ortam (Hafta 1)

Python 3.11 sanal ortamı:

```bash
python -m venv .venv            # Python 3.11 ile
.venv\Scripts\activate
pip install -r requirements.txt
```

Sistemde 3.11 yoksa: `pip install uv`, `uv python install 3.11`, `uv venv --python 3.11 .venv`, `uv pip install -r requirements.txt`.

## Veri setleri (Hafta 1)

```bash
python scripts/prepare_datasets.py              # dördünü indirir ve dönüştürür
python scripts/prepare_datasets.py HumanEval
```

Çıktı `data/processed/<veri_seti>.jsonl` (git'e eklenmez, komutla yeniden üretilir); `app/models/data_loader.py` ile okunur.

| Veri seti | Rol | Kaynak | Örnek |
|---|---|---|---|
| TestGenEvalLite | geliştirme | HF `kjain14/testgenevallite` (test + dev) | 175 |
| TestGenEval | ana deney | HF `kjain14/testgeneval` (test + dev; 3.8 GB'lık train split'i alınmadı) | 1420 |
| HumanEval | dış test | `openai/human-eval` | 164 |
| 67_Python_Code_Small | dış test | Herkese açık kaynağı yok: `.py` dosyaları `data/raw/python_code_small/` altına kopyalanmalı (`x.py` için varsa `test_x.py` hazır test olarak alınır) | – |

Ortak kayıt formatı (`app/models/data_loader.py` → `CodeSample`):

| Alan | Açıklama |
|---|---|
| `id` | `<veri_seti>/<ad>` |
| `dataset` | veri seti adı |
| `code` | test edilecek Python kodu |
| `tests` | veri setindeki hazır testler (pytest), yoksa `null` |
| `entry_point` | HumanEval'de test edilen fonksiyon |
| `split` | bölüm (`test`, `dev`, `all`) |
| `module_name` | test edilen kodun import adı |
| `standalone` | `False`: TestGenEval örnekleri gerçek depolara (django, sympy…) bağlı, tek başına çalışmaz |
| `meta` | veri setine özgü alanlar (repo, commit, baseline kapsamları…) |

## TestRunner (Hafta 2)

`app/models/test_runner.py`: kaynak + test kodunu geçici bir klasöre yazar, `coverage run --branch -m pytest` ile ayrı süreçte çalıştırır.

```python
from app.models.test_runner import TestRunner
r = TestRunner(timeout=30).run(source, tests, module_name="target")
r.compiled, r.passed, r.failed, r.line_coverage, r.branch_coverage, r.duration
```

Ön deneme: `python scripts/pytest_coverage_trial.py --limit 20` (HumanEval, ilk 20 problem):

| Testler | Ort. satır kapsamı | Ort. dal kapsamı (13 dallı problem) | Ort. süre |
|---|---|---|---|
| Veri setinin testleri | 100.0% | 98.7% | 0.84 sn |
| Yalnızca import | 32.9% | 0.0% | 0.81 sn |

Çıkarımlar:
- Bir çalıştırma ~0.8 sn, çoğu süreç başlatma maliyeti. RL'de adım başına tam çalıştırma pahalı olacak; Hafta 6'da coverage'ı süreç içinde (`coverage.Coverage` API) ölçmek veya paralel çalıştırmak düşünülmeli.
- HumanEval problemlerinin üçte birinde dal yok; ödülde dal kapsamı `None` ise yalnızca satır kapsamı kullanılmalı.

## ConfigManager ve Logger (Hafta 3)

`app/core/config.py` → `ConfigManager` (Singleton, thread-safe). Varsayılanlar `DEFAULTS` içinde; proje kökündeki isteğe bağlı `config.json` yalnızca değişen anahtarları içerir:

```json
{"runner": {"timeout": 60}, "logging": {"level": "DEBUG"}}
```

```python
from app.core.config import ConfigManager
cfg = ConfigManager()
cfg.get("runner.timeout"); cfg.path("paths.runs_dir"); cfg.set("runner.timeout", 10); cfg.save()
```

| Anahtar | Varsayılan | Açıklama |
|---|---|---|
| `paths.data_dir`, `paths.runs_dir`, `paths.logs_dir` | `data/processed`, `runs`, `logs` | proje köküne göre |
| `runner.timeout` | 30 | bir çalıştırmanın üst sınırı (sn) |
| `runner.python` | `null` | `null`: uygulamanın yorumlayıcısı |
| `runner.branch` | `true` | dal kapsamı |
| `runner.keep_workdir` | `false` | geçici klasör silinmesin |
| `logging.level`, `logging.file` | `INFO`, `app.log` | |

`app/core/logger.py` → `Logger` (Singleton): `app` logger'ına konsol + dönen dosya (`logs/app.log`, 1 MB × 3) handler'ı bir kez eklenir. `get_logger(__name__)` ya da doğrudan `logging.getLogger(__name__)` kullanan tüm `app.*` modülleri aynı çıktıya yazar. `app/main.py`'deki `basicConfig` ve controller'daki geçici logging bununla değiştirildi.

TestRunner taslağı: parametre verilmezse `runner.*` ayarlarını kullanır, her çalıştırmayı `DEBUG` seviyesinde loglar (zaman aşımı `WARNING`).

## TestRunner: pytest + coverage.py entegrasyonu (Hafta 4)

`RunResult` artık yalnızca toplamları değil ayrıntıları da taşır:

| Alan | Kaynak | Kullanım |
|---|---|---|
| `test_cases` → `TestCaseResult(name, outcome, duration, message)` | JUnit XML | arayüzde test listesi, US4 test sayısı |
| `executed_lines`, `missing_lines` | coverage JSON | kaynak kod ekranında kapsanmayan satırları boyamak |
| `missing_branches` → `(kaynak, hedef)` | coverage JSON | ödülde dal bonusu; hedef < 0: fonksiyondan çıkış |
| `functions` → `FunctionCoverage(name, start_line, line_coverage, branch_coverage, missing_lines)` | coverage JSON (7.6+) | çağrı grafiğinde düğüm başına kapsam |
| `exit_code` | pytest | `5`: hiç test toplanmadı |

- `summary()` yalnızca sayısal alanları döndürür (CSV / tablo); `to_dict()` hepsini.
- `module_name="pkg.sub.mod"` verilirse `pkg/__init__.py`, `pkg/sub/__init__.py`, `pkg/sub/mod.py` oluşturulur (TestGenEval modülleri için).
- Alt süreçte `PYTHONPATH` temizlenir, `.pyc` yazılmaz.
- `requirements.txt`: `coverage>=7.6` (fonksiyon bazında kapsam için).

Ön deneme tekrarlandı (HumanEval ilk 20): sonuçlar Hafta 2 ile aynı (veri setinin testleri %100 satır / %98.7 dal, yalnızca import %32.9 satır), ort. süre ~0.85 sn.

## Mutation score, test süresi, derleme oranı (Hafta 5, US5)

mutmut 3.x Windows'ta çalışmıyor (fork kullanıyor, WSL istiyor); cosmic-ray ise her ölçüm için oturum veritabanı ve ayar dosyası istiyor, RL'de adım başına kullanmak ağır. Bu yüzden mutmut'un temel operatörleri `app/models/mutation.py` içinde `ast` ile uygulandı, mutantlar TestRunner'ın geçici klasöründe ayrı pytest süreçlerinde (paralel) çalıştırılıyor.

| Operatör | Örnek |
|---|---|
| `binop` | `+`↔`-`, `*`↔`/`, `//`,`%`→`/`, `**`→`*`, `+=`→`-=` |
| `compare` | `<`↔`<=`, `>`↔`>=`, `==`↔`!=`, `is`↔`is not`, `in`↔`not in` |
| `boolop`, `not` | `and`↔`or`, `not x`→`x` |
| `number`, `bool`, `string` | `n`→`n+1`, `True`↔`False`, `'a'`→`'XXaXX'` (docstring hariç) |
| `return`, `loop` | `return x`→`return None`, `break`↔`continue` |

Tip ipuçları ve dekoratörler değiştirilmez.

```python
r = TestRunner(mutation=True, max_mutants=30).run(source, tests)
r.mutation_score, r.mutants_killed, r.mutants_total, r.mutation_duration
r.mutants  # [Mutant(id, line, operator, original, replacement, status, duration)]
```

- Durumlar: `killed`, `timeout` (öldürülmüş sayılır), `survived`, `no_coverage` (testlerin hiç çalıştırmadığı satırdaki mutant; çalıştırılmadan survived sayılır, zaman kazandırır).
- Skor = (killed + timeout) / toplam × 100. Hiç geçen test yoksa ölçülmez (`None`); kalan testler mutant çalıştırmalarında `--deselect` ile dışarıda bırakılır.
- Mutant zaman aşımı: varsayılan temel çalıştırmanın 3 katı + 2 sn (sonsuz döngü mutantları için).
- `test_time`: JUnit'ten testlerin kendi süresi; `duration` süreç başlatma ve coverage dahil toplam süre.
- Derleme oranı tek çalıştırmada `compiled` (0/1); toplu ölçümde `aggregate(results)["compile_rate"]`. `aggregate` aynı zamanda ort. geçme oranı, kapsam, mutation score ve süreleri verir (US4/US5 ekranı için).

| Anahtar | Varsayılan | Açıklama |
|---|---|---|
| `mutation.enabled` | `false` | TestRunner her çalıştırmada mutation ölçsün mü |
| `mutation.max_mutants` | 30 | çalıştırma başına üst sınır (seed'li, tekrarlanabilir seçim); `null`: hepsi |
| `mutation.timeout` | `null` | mutant başına sn; `null`: otomatik |
| `mutation.workers` | `null` | paralel süreç; `null`: işlemci sayısı |
| `mutation.seed` | 0 | |

Ön deneme: `python scripts/pytest_coverage_trial.py --limit 20 --mutation` (HumanEval ilk 20, sınır yok):

| Testler | Derleme | Ort. satır | Ort. mutation score | Ort. mutation süresi | Ort. test süresi |
|---|---|---|---|---|---|
| Veri setinin testleri | 100% | 100.0% | 92.6% | 1.0 sn | 1.6 ms |
| Yalnızca import | 100% | 32.9% | 0.0% | ~0 sn (hepsi `no_coverage`) | 1.7 ms |

Çıkarımlar:
- %100 satır kapsamı yüksek mutation score anlamına gelmiyor (`humaneval_19`: %100 satır, %13 mutation). Ödülde kapsamın yanında mutation score da olmalı.
- Testlerin kendi süresi milisaniye düzeyinde; çalıştırma süresinin neredeyse tamamı süreç başlatma. Mutation, problem başına ~1 sn ekliyor; RL eğitiminde her adımda değil, bölüm sonunda ölçülmeli.

## Açık konular
- 67_Python_Code_Small dosyalarının kaynağı.
- `requirements.txt`'teki `cosmic-ray` artık kullanılmıyor; Kişi B ile konuşulup kaldırılabilir.
