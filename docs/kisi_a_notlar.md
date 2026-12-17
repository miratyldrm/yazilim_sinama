# Kişi A: Hafta 1–9 notları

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

## RL ortamı ve ilk DQN eğitimi (Hafta 6, US3)

Kod `app/models/rl/` altında:

| Dosya | İçerik |
|---|---|
| `inputs.py` | Fonksiyon imzası analizi (`analyze`), koddaki sabitler, stratejiye göre argüman üretimi (`make_args`) |
| `sandbox.py`, `sandbox_worker.py` | Test edilen modülü kalıcı bir alt süreçte yükler, çağrıları coverage.py altında çalıştırır |
| `env.py` | `TestGenEnv` (Gymnasium): `reset`, `step`, ödül; üretilen testlerin pytest dosyası (`tests_code()`) |
| `agent.py` | `train_dqn` (Stable-Baselines3 DQN), `load_agent`, `run_episode`, `evaluate`, `summarize` |

### Ortam

- **Bölüm:** bir kod örneği için test paketi oluşturmak. Başlangıç kapsamı yalnızca `import` ile çalışan satırlar.
- **Eylem (11, ayrık):** ajan değer değil *girdi stratejisi* seçer; değer, parametrenin türüne göre üretilir.

| Strateji | int örneği | Diğer türler |
|---|---|---|
| `doctest` | docstring'deki `>>> f(...)` örneği | yoksa `small` |
| `zero`, `one` | 0, 1 | `""`, `[]`, `None` (Optional); tek karakter, tek elemanlı liste |
| `small`, `negative`, `large` | 2–10, −1…−10, 50–2000 | kısa / beklenmeyen karakterli / uzun metin ve listeler |
| `literal`, `boundary` | koddaki sabit; sabit ± 1 | koddaki metin sabitleri; bir karakter eksiği / fazlası |
| `special` | kare, asal, küp | palindrom, tekrarlı karakter; tekrarlı ve sıralı liste |
| `mixed` | her parametreye ayrı rastgele strateji | |
| `mutate` | kapsam kazandıran önceki girdinin küçük değişimi (±1, eleman sil/ekle, ters çevir) | |

- **Parametre türü** sırasıyla tip ipucu → docstring örneği → varsayılan değer → parametre adı (`n`, `text`, `lst`…) ile bulunur. Hiçbiri yoksa int denenir, `TypeError`/`AttributeError` geldikçe str → list → float'a geçilir. (HumanEval'de 205 parametrenin 140'ında tip ipucu yok.)
- **Hedef fonksiyon:** `entry_point` varsa o, yoksa modül seviyesindeki `_` ile başlamayan fonksiyonlar; her adımda en çok eksik satırı olan seçilir. Sınıf metotları şimdilik hedef değil.
- **Adım:** fonksiyon çağrılır; yeni satır veya dal kapsıyorsa dönüş değeriyle (ya da istisnasıyla) birlikte pakete test olarak eklenir (regresyon testi: `assert f(2) == 4`, `pytest.approx`, `pytest.raises`). Kapsam eklemeyen çağrı teste dönüşmez; paket küçük kalır.
- **Gözlem (48 değer, 0–1):** satır/dal kapsamı, kalan adım, son adımın sonucu, hedef fonksiyonun parametre türleri ve büyüklüğü, koddaki sabit sayısı, strateji başına kullanım sayısı ve bu bölümdeki başarı oranı. Kod metni gözlemde yok; ajan görmediği kodlarda da çalışır.
- **Ödül (ilk hali):** Δsatır kapsamı + Δdal kapsamı (0–1) − 0.01 adım maliyeti.
- **Bitiş:** tam kapsam (`terminated`); 20 adım veya art arda 8 kazançsız adım (`truncated`).

```python
from app.models.rl.env import TestGenEnv
from app.models.rl.agent import train_dqn, as_policy, run_episode

result = train_dqn(samples, total_timesteps=20_000, save_path="runs/models/dqn",
                   on_episode=lambda log: ..., should_stop=lambda: False)   # arayüz için (#19)
env = TestGenEnv(samples)
log = run_episode(env, as_policy(result.model), sample)   # log.line_coverage, log.tests
print(env.tests_code())
```

### Sandbox

Hafta 2'deki çıkarım doğrulandı: RL adımı için süreç başlatmak fazla pahalı. Modül bir kez alt sürece yüklenir, her çağrı coverage API'si ile ölçülür.

| | TestRunner (yeni süreç) | Sandbox |
|---|---|---|
| Bir ölçüm | ~0.85 sn | ~0.2 ms (küçük modül), ~1–4 ms (3000 satırlık modül) |

- Kapsam tanımı TestRunner ile aynı (coverage JSON raporundaki satırlar ve dal yayları); `tests/test_rl_env.py` aynı testlerin iki yolla aynı kapsamı verdiğini doğrular.
- Sonsuz döngü: çağrı `rl.call_timeout` (2 sn) içinde dönmezse süreç öldürülür, sonraki istekte modül yeniden yüklenir. Kapsam birikimini ortam tuttuğu için kaybolmaz.
- Test edilen kodun `print` çıktısı yutulur; süreç geçici bir klasörde çalışır.
- Güvenlik: `os`, `shutil`, `subprocess`, `pathlib`… modüllerinden gelen bir adı ya da `open`/`eval`/`exec`'i (doğrudan veya modül içindeki başka bir fonksiyon üzerinden) kullanan fonksiyonlar rastgele girdiyle çağrılmaz. Bu bir ad taramasıdır, tam yalıtım değildir.
- Örnek başına modül bir kez import edilir, sonraki bölümlerde yalnızca kapsam sıfırlanır (modül seviyesindeki değişkenler sıfırlanmaz).

### Hangi örnekler çalıştırılabiliyor

TestGenEval örnekleri gerçek depolara bağlı (`standalone=False`). Kod dosyası tek başına import edilmeye çalışılıyor; kurulu paketlerle (sympy torch ile geliyor) import edilebilen ve çağrılabilir fonksiyonu olanlar kullanılıyor:

| Veri seti | Örnek | Kullanılabilir | Neden |
|---|---|---|---|
| HumanEval | 164 | 163 | `humaneval_160` `eval` kullandığı için çağrılmıyor |
| TestGenEvalLite | 175 | **18** (16 sympy, 2 pytest) | kurulu olmayan paketler (62 django; scipy, astroid…), göreli import, sympy sürüm uyumsuzluğu ya da yalnızca sınıf içeren modül |

### İlk DQN eğitimi

`python scripts/train_dqn.py --dataset TestGenEvalLite --eval-dataset HumanEval` (20 000 adım, 1403 bölüm, 55 sn; `rl.*` varsayılanları). Örnek başına bir bölüm:

| Veri seti | Politika | Satır | Dal | Tam kapsanan | Test | Adım |
|---|---|---|---|---|---|---|
| TestGenEvalLite (eğitim, 18) | yalnızca import | 26.0% | – | 0 | 0 | – |
| | rastgele | 33.1% | 7.0% | 0 | 3.1 | 14.4 |
| | DQN | 33.8% | 7.9% | 0 | 3.1 | 14.1 |
| HumanEval (görülmedi, 163) | yalnızca import | 24.6% | – | 0 | 0 | – |
| | rastgele | 93.8% | 85.2% | 134 | 1.7 | 4.4 |
| | DQN | 92.8% | 82.4% | 126 | 1.4 | 4.2 |

Çıkarımlar:
- Hat uçtan uca çalışıyor (ortam → DQN → kayıt → test dosyası), ama bu ilk ajan rastgeleden ayırt edilemiyor: TestGenEvalLite'taki fark örnek başına tek bölümle gürültü düzeyinde, HumanEval'de rastgelenin gerisinde.
- Ödül sinyali zayıf: 1700 satırlık bir modülde yeni kapsanan 5 satır +0.003 ödül, adım maliyeti 0.01. Bölüm ödüllerinin neredeyse tamamı adım maliyeti. Hafta 7'de ödül, başlangıçta eksik olan satırlara oranlanmalı.
- HumanEval'de rastgele strateji ortalama 4.4 adımda %93.8'e ulaşıyor; ajanın kazanabileceği pay küçük (tam kapsanamayan 29 problem ve adım sayısı).

| Anahtar | Varsayılan | Açıklama |
|---|---|---|
| `paths.models_dir` | `runs/models` | eğitilmiş ajanlar (`.zip`) |
| `rl.max_steps`, `rl.patience` | 20, 8 | bölüm sınırları |
| `rl.call_timeout` | 2.0 | sandbox'ta tek çağrı (sn) |
| `rl.seed` | 0 | |
| `rl.reward` | `coverage` | ödül ayarı (Hafta 7) |
| `rl.total_timesteps` | 20000 | |
| `rl.learning_rate`, `rl.gamma` | 5e-4, 0.95 | |
| `rl.buffer_size`, `rl.batch_size`, `rl.learning_starts`, `rl.target_update_interval` | 50000, 64, 500, 500 | |
| `rl.exploration_fraction`, `rl.exploration_final_eps` | 0.4, 0.05 | epsilon 1.0'dan 0.05'e, eğitimin ilk %40'ında |
| `rl.net_arch` | `[64, 64]` | Q ağı |

## Ödül fonksiyonu ayarı ve RL ile cover rate (Hafta 7, US3)

### Ödül

`app/models/rl/reward.py` → `RewardConfig`; ortam `TestGenEnv(reward=...)` ya da `rl.reward` ayarı ile hazır ayar adı, alan sözlüğü veya `RewardConfig` alır.

```
ödül = line_weight × satır_kazancı + branch_weight × dal_kazancı
       − step_cost − (sonuca göre ceza) + (tam kapsamda full_bonus)
```

| Alan | Açıklama |
|---|---|
| `normalize` | kazancın ölçeği. `total`: yeni kapsanan / modüldeki tüm satırlar; `missing`: / bölüm başında eksik olanlar; `count`: yeni satır sayısı / `count_scale` (en çok 1) |
| `line_weight`, `branch_weight` | satır ve dal kazancının ağırlığı |
| `step_cost` | her adımda |
| `no_gain_penalty`, `duplicate_penalty`, `error_penalty` | yeni kapsam yok / aynı girdi yeniden üretildi / zaman aşımı |
| `full_bonus` | tam satır ve dal kapsamı |

| Hazır ayar | İçerik |
|---|---|
| `coverage` (varsayılan) | Hafta 6'daki ödül: `total`, adım maliyeti 0.01 |
| `missing` | `normalize="missing"` |
| `count` | `normalize="count"` (10 satır = 1.0) |
| `shaped` | `count` + cezalar (0.02 / 0.05 / 0.1) + tam kapsam bonusu 0.5 |
| `branch` | `shaped`, satır 0.5 / dal 1.5 ağırlıklı |

### Ayar deneyi (TestGenEvalLite)

`python scripts/reward_tuning.py --dataset TestGenEvalLite`: her ayar için 3 farklı seed ile 20 000 adımlık DQN; ölçüm ödülden bağımsız (18 örnek × 5 bölüm ortalaması, sandbox kapsamı):

| Ödül | Satır | Dal | 3 eğitimde en kötü / en iyi satır | Test | Adım |
|---|---|---|---|---|---|
| rastgele | 33.28% | 7.32% | – | 3.1 | 14.3 |
| `coverage` | **33.64%** | **7.73%** | 33.56 / 33.75 | 3.1 | 14.2 |
| `missing` | 33.54% | 7.71% | 33.40 / 33.64 | 3.1 | 14.3 |
| `count` | 32.74% | 6.77% | 32.54 / 32.99 | 3.2 | 14.4 |
| `shaped` | 32.81% | 6.83% | 32.59 / 33.15 | 3.2 | 14.3 |
| `branch` | 32.75% | 6.80% | 32.49 / 33.09 | 3.1 | 14.2 |

Çıkarımlar:
- `coverage` ve `missing` üç eğitimin üçünde de rastgelenin üstünde, ama fark 0.3–0.4 puan. `count` tabanlı üç ayar üç eğitimde de rastgelenin altında kaldı; cezalar ve bonus yardımcı olmadı. Varsayılan `coverage` olarak bırakıldı.
- Farkların küçük olmasının nedeni ödül değil, bu veri setinde eylemin etkisinin küçük olması. Her adımda aynı stratejiyi seçen 11 sabit politikanın satır kapsamı %32.5 (`zero`) ile %33.7 (`doctest`) arasında; rastgele strateji 200 adımda bile %35.8'de kalıyor. Sympy/pytest modüllerindeki fonksiyonlar ifade ve nesne bekliyor; int/str/list girdileriyle import'un (%26.0) üstüne çıkılabilen pay birkaç puan. Ajan bu tavana (en iyi sabit strateji) ulaşıyor.
- Ödül ayarının etkisini görebilmek için stratejinin fark yarattığı küçük fonksiyonlardan oluşan bir geliştirme seti gerekli; HumanEval dış test olduğu için ayar seçiminde kullanılmadı.

### RL ile cover rate

`generate_tests(env, sample, policy)` bir bölüm oynatır, üretilen test dosyasını TestRunner ile (ayrı süreç, pytest + coverage.py) çalıştırır; raporlanan cover rate budur (`GenerationResult.run`). Yeniden çalıştırmada geçmeyen testler (dönüş değeri süreçten sürece değişen fonksiyonlar) paketten çıkarılır ve ölçüm tekrarlanır. Hiç test üretilemezse dosya yalnızca modülü import eder.

`python scripts/rl_evaluate.py --model runs/models/dqn_TestGenEvalLite_coverage_s1.zip --dataset <veri seti> --random` (TestRunner ölçümü, örnek başına bir bölüm; çıktı `runs/rl_<veri_seti>.csv` ve `runs/generated/<veri_seti>/<politika>/test_*.py`):

| Veri seti | Politika | Derleme | Geçen test | Satır | Dal | Tam kapsanan | Test | Adım | Çıkarılan test |
|---|---|---|---|---|---|---|---|---|---|
| TestGenEvalLite (eğitim, 18) | DQN | 100% | 100% | 33.7% | 8.0% | 0 | 3.2 | 14.6 | 4 |
| | rastgele | 100% | 100% | 33.1% | 7.0% | 0 | 2.9 | 14.4 | 3 |
| HumanEval (görülmedi, 163) | DQN | 100% | 100% | 91.9% | 80.6% | 124 | 1.5 | 4.3 | 0 |
| | rastgele | 100% | 100% | 93.9% | 85.3% | 133 | 1.7 | 4.4 | 0 |

- US3'ün ölçüm tarafı tamam: ajan eğitilebiliyor, ürettiği testler derleniyor ve geçiyor, satır ve dal kapsamı TestRunner ile raporlanıyor. Sandbox ve TestRunner kapsamları, çıkarılan testler dışında aynı.
- **Ajan rastgele politikayı geçemiyor.** TestGenEvalLite'ta 0.6 puan önde (gürültü düzeyi), görmediği HumanEval'de 2 puan geride: sympy modüllerinde öğrendiği strateji sırası küçük fonksiyonlara taşınmıyor. Şartnamedeki "RL yakınsamıyor" riskinin gerçekleşmiş hali; Kişi B'nin baseline karşılaştırması (#21) bu tabloyla aynı sonucu verecektir.
- Sonraki adım için seçenekler: eğitim setini büyütmek (TestGenEval'in çalıştırılabilir alt kümesi), eylemi daha etkili kılmak (hedef fonksiyon seçimini ajana bırakmak, modüldeki sınıfları ve nesneleri girdi olarak kullanmak).
- `TestRunner`: test edilen kodun çıktısı konsol kodlamasında değilse sonuç okunamıyordu; `errors="replace"` eklendi.

## Ana deneyler: TestGenEval (Hafta 8, US6)

### Hangi örnekler

Çalıştırılabilir alt küme kullanıldı, paket kurulmadı. django, scipy, pvlib… kurulsa bile veri setindeki kod belirli commit'lere ait ve kurulu sürümle uyuşmayabilir. Ayrıca en büyük kayıp paket değil: 412 örnek yalnızca sınıf içeriyor. Bu paketler PyInstaller ile paketlenecek .exe'yi de büyütürdü.

`agent.usable_samples(env, samples)`: sandbox'a yüklenebilen ve çağrılabilir fonksiyonu olan örnekler. Elenme nedenleri `env.unusable` içinde kalır.

| | Örnek |
|---|---|
| TestGenEval | 1420 |
| Kullanılabilir | **101** (sympy 53, pytest 14, django 8, matplotlib 8, pvlib 7, sphinx 5, astropy 2, sqlfluff 2, seaborn 1, astroid 1) |
| Geliştirme (eğitim) | 28: `dev` split'i + ödül ayarında kullanılan TestGenEvalLite örnekleri (Lite, TestGenEval'in alt kümesi) |
| Test (ölçüm) | 73: kalanlar; eğitimde ve ödül ayarında hiç görülmedi |

| Elenme nedeni | Örnek |
|---|---|
| çağrılabilir modül fonksiyonu yok (yalnızca sınıf) | 412 |
| django kurulu değil | 259 |
| göreli import | 139 |
| scipy / pvlib / docutils / pydicom / astroid… kurulu değil | 100 / 57 / 49 / 49 / 22 … |
| sympy sürüm uyumsuzluğu (`sympy.core.compatibility`) | 33 |

### Deney

`python scripts/experiments.py` (3 seed × 20 000 adımlık DQN, `coverage` ödülü, mutation açık; ~6.5 saat). Her seed için ajan geliştirme setinde eğitilir. Ajan ve rastgele üretim aynı seed ile test setinde birer bölüm oynar. Üretilen testler TestRunner ile (pytest + coverage.py + mutation, en çok 30 mutant) ölçülür.

Çıktı: `runs/experiments/usable_TestGenEval.json`, `TestGenEval_runs.csv` (örnek × politika × seed), `TestGenEval_summary.csv` (politika başına, seed'ler arası std ile; rapor ekranı #24 bunu okuyabilir), `runs/models/dqn_TestGenEval_s<seed>.zip`.

| Politika (73 test örneği) | Derleme | Geçen test | Satır | Dal | Mutation | Tam kapsanan | Test | Adım |
|---|---|---|---|---|---|---|---|---|
| yalnızca import | 100% | – | 23.9% | 0.6% | – | 0 | 0 | – |
| rastgele (3 seed) | 100% | 100% | 32.0% ± 0.08 | 10.2% ± 0.16 | 4.3% ± 0.35 | 3 | 3.4 | 13.4 |
| DQN (3 seed) | 100% | 100% | 32.0% ± 0.30 | 10.0% ± 0.36 | 4.3% ± 0.29 | 3 | 3.2 | 12.9 |

Depo bazında satır kapsamı (import → rastgele / DQN): django 31.2 → 49.6 / 49.6, pytest 35.6 → 38.3 / 38.2, sympy 20.8 → 29.6 / 29.6, matplotlib 20.2 → 26.8 / 26.7, sphinx 17.3 → 22.1 / 22.1, astropy 18.4 → 23.2 / 23.3.

Çıkarımlar:
- US6'nın ölçüm tarafı tamam: görülmemiş 73 gerçek proje modülünde üretilen testlerin tamamı derleniyor ve geçiyor. Satır kapsamı import'a göre +8.1 puan, dal kapsamı +9.5 puan artıyor. Yeniden çalıştırmada geçmediği için 7 test (438 üretimde) çıkarıldı; zaman aşımı yok.
- **DQN ile rastgele üretim arasında fark yok** (32.0% / 32.0%). Örnek × seed bazında DQN 20 durumda önde, 43 durumda geride, 156 durumda eşit. Ajan aynı kapsama biraz daha az adım (12.9 / 13.4) ve testle (3.2 / 3.4) ulaşıyor. Hafta 7'deki sonuçla tutarlı: bu modüllerde girdi stratejisi seçimi kapsamı belirleyen etken değil.
- Mutation score düşük (%4.3). Testler regresyon testi (dönüş değerini sabitliyor) ve modüllerin yalnızca küçük bir kısmını çalıştırıyor. Rastgele seçilen 30 mutantın çoğu `no_coverage`.
- Süre: üretim ve ölçüm örnek başına ~1.5 sn. Mutation ise büyük modüllerde örnek başına ortalama 45 sn sürüyor (her mutant ayrı süreçte sympy/django'yu yeniden import ediyor). Deney süresinin neredeyse tamamı mutation.

## White box testler ve sonuçların raporlanması (Hafta 9)

### White box testler (#25)

`tests/test_white_box.py`, ayrıntı `docs/white_box_testler.md`. 4 birim, 26 test; test case'ler karar noktalarından türetildi, her birim yalnızca bu testlerle %100 dal kapsamında.

| ID | Birim | Araç |
|---|---|---|
| WB-1 | `reward.Progress.gain`, `reward.compute` | pytest |
| WB-2 | `TestGenEnv.step` (gain / sabır / adım sınırı / tam kapsam) | pytest |
| WB-3 | `TrainingView.add_episode`, `_on_start`, `set_running` | pytest-qt |
| WB-4 | `experiment_report.verdict` | pytest |

Toplam test sayısı 119 → 145.

### HumanEval dış testi

`python scripts/experiments.py --external HumanEval`: eğitim yok; Hafta 8'deki `dqn_TestGenEval_s{0,1,2}.zip` ajanları HumanEval'in kullanılabilir 163 örneğinde aynı düzenle (import, rastgele, DQN, mutation) ölçüldü (~1 saat). Hafta 7'deki HumanEval ölçümü TestGenEvalLite ajanıyla, tek seed ve mutation'sızdı; bu onun yerini alır.

| Politika (163 örnek) | Derleme | Geçen | Satır | Dal | Mutation | Tam kapsanan | Test | Adım |
|---|---|---|---|---|---|---|---|---|
| yalnızca import | 100% | – | 24.6% | 0.0% | – | 0 | 0 | – |
| rastgele (3 seed) | 100% | 100% | 93.5% ± 0.50 | 84.6% ± 0.65 | 64.0% ± 0.97 | 131 | 1.6 | 4.4 |
| DQN (3 seed) | 100% | 100% | 92.9% ± 0.53 | 83.3% ± 1.67 | 65.7% ± 1.42 | 128.7 | 1.5 | 4.3 |

- Örnek × seed: DQN 32 önde, 41 geride, 416 eşit. Çıkarılan test ve zaman aşımı yok.

### Dal koşulu özellikleri (olumsuz sonuç)

Gözleme hedefteki kapsanmamış dalların koşul türleri eklendi (`branch_features`, `env.BRANCH_FEATURES` + "kapsanmamış dal yok", 48 → 59 değer). `python scripts/experiments.py --branch-features --tag dal --no-mutation` ve `--external HumanEval --tag dal --no-mutation` (modeller `dqn_TestGenEval_dal_s*.zip`, ana deneyin dosyaları korunur).

| Satır kapsamı | Rastgele | DQN (dal) | Ana DQN |
|---|---|---|---|
| TestGenEval | 32.0% ± 0.09 | 31.8% ± 0.11 | 32.0% ± 0.30 |
| HumanEval | 93.5% ± 0.50 | 90.6% ± 0.94 | 92.9% ± 0.53 |

İyileşme yok; HumanEval'de daha kötü (dal %78.2 / %84.6, tam kapsanan 117 / 131). Seçenek varsayılan olarak kapalı kaldı, ana sonuçlar değişmedi. CSV'ler `docs/results/ablation/`.
- Sonuç Hafta 7 ile aynı yönde: satır ve dal kapsamında rastgele biraz önde, fark seed sapmasının hemen üstünde.

### Kapsanmayan satırlar nerede?

`python scripts/coverage_gaps.py` (TestGenEval test seti, seed 0, mutation kapalı): kapsanmayan satırları üst düzey tanıma göre sınıflandırır.

| Satırın yeri | Satır | Kapsam DQN / rastgele | Kapsanmayanların payı |
|---|---|---|---|
| sınıf | 22306 | 22.3% / 22.4% | 68.5% |
| hedef fonksiyon | 5917 | 24.0% / 24.5% | 17.8% |
| hedef dışı fonksiyon | 3886 | 11.3% / 11.9% | 13.6% |
| modül seviyesi | 1329 | 97.6% / 97.6% | 0.1% |

Açık konulardaki "en büyük kazanç sınıf desteğinde" tahmini doğrulandı: eksiklerin üçte ikisi ajanın çağıramadığı metotlarda. Hedef fonksiyonların da yalnızca dörtte biri kapsanıyor; girdi türleri (ifade, nesne) ikinci darboğaz.

### Teslim dosyaları

- Deney sonuçları `docs/results/` altına kopyalandı (`runs/` git'e girmiyor). Deney Raporu ekranı ve `.exe` bu kopyayı okur.
- `scripts/build_exe.ps1` olmayan `dqn_HumanEval.zip` yerine `dqn_TestGenEval_s0.zip` modelini ve `docs/results`'ı paketin yanına kopyalıyor.

## Açık konular
- **RL ajanı rastgele üretimi geçemiyor** (Hafta 7 ve Hafta 8 tabloları). Final raporda risk olarak yazılmalı. Kalan sürede iyileştirme yapılacaksa en büyük kazanç sınıf desteğinde (aşağıda).
- TestGenEval'de çalıştırılabilir alt küme (101/1420) kullanıldı (Hafta 8). Kapsam dışı kalanların nedenleri `runs/experiments/usable_TestGenEval.json` içinde.
- Sınıf metotları hedef alınmıyor; yalnızca sınıf içeren 412 TestGenEval örneği bu yüzden kullanılamıyor.
- 67_Python_Code_Small dosyalarının kaynağı bulunamadı; final raporda bu veri setiyle deney yapılmadığı yazıldı.
- `requirements.txt`'teki `cosmic-ray` artık kullanılmıyor; Kişi B ile konuşulup kaldırılabilir.

### Açık dosya ve proje ile RL (Ödev 3 denemesi)

- `data_loader.import_root/load_source_file/load_project`: dosyanın import kökü (`__init__.py` içermeyen ilk üst klasör) `meta["paths"]` olarak saklanır; `Sandbox.load(..., paths)` bunu alt sürecin `sys.path`'ine, `TestRunner.run(..., paths)` test klasörüne yazdığı `conftest.py` ile ekler. Böylece `from src.maze import …` gibi proje içi importları olan dosyalar da test edilebilir.
- Sonuçlar ekranı: dosya açıldıysa veri seti kutusunda "Açık dosya: X.py" ve "Dosyanın projesi: Y" seçenekleri.
- `experiments.py --project KLASOR`: Ödev 3 (labirent) sonuçları final rapor 4.5'te; `docs/results/Odev3_Labirent_*`. Ödev 3 pygame kullandığı için ölçüm geliştirme ortamında yapıldı (`uv pip install pygame==2.6.1`); `.exe` içinde pygame yok.
- Testler: `tests/test_project_source.py` (5 test), toplam 152.
