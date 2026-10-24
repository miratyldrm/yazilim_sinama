# Kişi A: Hafta 1–2 notları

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

## Açık konular
- 67_Python_Code_Small dosyalarının kaynağı.
- mutmut 2.5 Windows'ta kısıtlı çalışabilir; Hafta 5'te denenecek, olmazsa cosmic-ray.
