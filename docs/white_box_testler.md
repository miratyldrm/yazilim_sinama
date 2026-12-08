# White Box Testler (#25)

**Hazırlayan:** Kişi A · **Dosya:** `tests/test_white_box.py` · **Araçlar:** pytest, pytest-qt

Şartname en az 3 white box test ister (pytest-qt ve pytest). Burada 4 birim için 26 test case var.
Black box testlerden (STD, `docs/std_test_dokumani.md`) farkı: test case'ler gereksinimden değil,
birimin kaynak kodundaki **karar noktalarından** türetildi. Her karar noktasının iki yönü (doğru /
yanlış) en az bir kez çalıştırılır (dal kapsamı); bağımsız yollar ayrı test case'lerdir (temel yol testi).

```
.venv\Scripts\python -m pytest tests/test_white_box.py -v
.venv\Scripts\python -m coverage run --branch -m pytest tests/test_white_box.py
.venv\Scripts\python -m coverage report -m --include=app/models/rl/reward.py,app/models/rl/env.py,app/views/training_view.py,app/models/experiment_report.py
```

| ID | Birim | Araç | Test | Hedef birimde dal kapsamı |
|---|---|---|---|---|
| WB-1 | `reward.Progress.gain`, `reward.compute`, `RewardConfig.__post_init__` | pytest | 12 | %100 |
| WB-2 | `TestGenEnv.step` (bitiş koşulları) | pytest | 4 | %100 |
| WB-3 | `TrainingView.add_episode`, `_on_start`, `set_running` | pytest-qt | 4 | %100 |
| WB-4 | `experiment_report.verdict` | pytest | 6 | %100 |

"Hedef birimde dal kapsamı": yalnızca bu dosyadaki testler çalıştırıldığında, tablodaki fonksiyonların
satır ve dallarının tamamı çalışıyor (coverage raporunda bu fonksiyonların satırları eksik listesinde yok).
Modüllerin geri kalanı bu testlerin hedefi değil.

## WB-1 · Ödül fonksiyonu (`app/models/rl/reward.py`)

```python
def gain(self, cfg):
    if not self.new:                        # D1
        return 0.0
    if cfg.normalize == "count":            # D2
        return min(1.0, self.new / cfg.count_scale)
    base = self.missing_at_reset if cfg.normalize == "missing" else self.total   # D3
    return self.new / base if base else 0.0                                     # D4

def compute(cfg, lines, branches, outcome, full_coverage):
    reward = cfg.line_weight * lines.gain(cfg) + cfg.branch_weight * branches.gain(cfg) - cfg.step_cost
    reward -= {"no_gain": ..., "duplicate": ..., "error": ...}.get(outcome, 0.0)  # D5
    if full_coverage:                                                             # D6
        reward += cfg.full_bonus
```

`gain` için çevrimsel karmaşıklık 5 (4 karar + 1), dolayısıyla 5 bağımsız yol; `min` kesmesi için bir case daha eklendi.

| Test case | Yol | Girdi | Beklenen |
|---|---|---|---|
| `test_wb1_gain_yollari[D1 doğru]` | D1 doğru | new=0 | 0.0 |
| `[D2 doğru, sınır altında]` | D1 yanlış, D2 doğru | new=4, count_scale=10 | 0.4 |
| `[D2 doğru, 1.0'da kesilir]` | D2 doğru, `min` sınırı | new=25 | 1.0 |
| `[D3 doğru]` | D2 yanlış, D3 doğru, D4 yanlış | new=5, eksik=20 | 0.25 |
| `[D3 yanlış]` | D3 yanlış, D4 yanlış | new=5, toplam=100 | 0.05 |
| `[D4 doğru]` | D4 doğru (sıfıra bölme yok) | new=3, toplam=0 | 0.0 |
| `test_wb1_compute_yollari` (5 case) | D5'in dört kolu (`gain` → ceza 0, `no_gain`, `duplicate`, `error`); D6 doğru / yanlış | ağırlıklar 1 / 2, cezalar 0.02 / 0.05 / 0.1, bonus 0.5 | elle hesaplanan ödül |
| `test_wb1_gecersiz_normalize_reddedilir` | `__post_init__` doğrulaması | `normalize="yok"` | `ValueError` |

## WB-2 · Ortam adımı (`TestGenEnv.step`, `app/models/rl/env.py`)

```python
if outcome == "gain":                                                # D1
    self._streak = 0
else:
    self._streak += 1
terminated = lines >= statements and branches >= all_branches        # D2
truncated = not terminated and (steps >= max_steps                   # D3a
                                or streak >= patience)               # D3b
if terminated or truncated:                                          # D4
    info["episode_log"] = self.episode_log()
```

Kod: `sign(x)` (iki `if`, 4 dal) ve dalsız `ident(x)`.

| Test case | Yol | Senaryo | Beklenen |
|---|---|---|---|
| `test_wb2_kazanc_bolum_devam` | D1 doğru, D2 / D3 / D4 yanlış | `sign(1)` | `gain`, sayaç 0, bölüm sürer, `episode_log` yok |
| `test_wb2_kazancsiz_adimlar_sabirla_kesilir` | D1 yanlış (sayaç artar), D3b doğru, D4 doğru | `sign(1)`, ardından iki kez `sign(2..10)`, sabır 2 | önce sayaç 1 ve bölüm sürer, sonra sayaç 2 ve `truncated` |
| `test_wb2_adim_siniri_kazanirken_de_keser` | D1 doğru ama D3a doğru | en çok 2 adım, sabır 10 | ikinci adım kazanç olsa da `truncated` |
| `test_wb2_tam_kapsam_adim_siniriyla_ayni_anda` | D2 doğru ve D3a doğru: `not terminated` kısa devresi | `ident(1)`, en çok 1 adım | `terminated`, `truncated` **yanlış**; dal yokken D2'nin dal koşulu (0 ≥ 0) doğru |

Son case, aynı adımda hem tam kapsam hem adım sınırı oluştuğunda bölümün "kesildi" değil "bitti" sayıldığını doğrular. Gymnasium'da bu ayrım ajanın değer tahminini etkiler.

## WB-3 · RL eğitim ekranı (`TrainingView`, `app/views/training_view.py`, pytest-qt)

```python
def add_episode(self, reward, line, branch, timesteps, total):
    if branch >= 0:                                                  # D1
        self.branches.append(branch)
    self.progress.setValue(min(100, int(100 * timesteps / max(total, 1))))   # D2, D3
    branch_mean = _recent_mean(self.branches)
    ... "–" if branch_mean is None else f"{branch_mean:.1f}"                  # D4

def _on_start(self):
    if self.dataset_box.currentText():                               # D5
        self.start_requested.emit(...)

def set_running(self, running):
    self.start_button.setEnabled(not running and self.dataset_box.count() > 0)   # D7
    ...
    if running:                                                      # D6
        self._reset_history(); self.progress.setValue(0)
```

| Test case | Yol | Beklenen |
|---|---|---|
| `test_wb3_dal_yoksa_kart_tire_gosterir` | D1 yanlış + D4 doğru, sonra D1 doğru + D4 yanlış | dal kartı önce "–", sonra "30.0" |
| `test_wb3_ilerleme_sinirlari` | D2: adım > toplam; D3: toplam 0 | ilerleme 100'de kalır; sıfıra bölme hatası yok, 0 |
| `test_wb3_baslat_sinyali_yalnizca_veri_seti_varken` | D5 yanlış (`qtbot.assertNotEmitted`), D5 doğru (`qtbot.waitSignal`) | sinyal yalnızca veri seti seçiliyken, `["HumanEval", 2000]` argümanlarıyla |
| `test_wb3_calisma_durumu_dugmeleri` | D6 doğru / yanlış; D7'nin `count() > 0` kolu | çalışırken geçmiş silinir, başlat kapalı, durdur açık; veri seti yoksa durunca da başlat kapalı |

## WB-4 · Deney raporu hükmü (`experiment_report.verdict`)

```python
if not rl or not rnd or rl["line_coverage"] is None or rnd["line_coverage"] is None:   # D1
    return "... yeterli veri yok."
diff = rl - rnd
noise = max(rl_std or 0.0, rnd_std or 0.0)
if abs(diff) <= noise:                                               # D2
    return "... anlamlı fark yok ..."
better = "RL" if diff > 0 else "Rastgele üretim"                     # D3
```

| Test case | Yol | Girdi (satır kapsamı) | Beklenen |
|---|---|---|---|
| `test_wb4_hukum_yollari[0]` | D1: satır yok | `[]` | yeterli veri yok |
| `[1]` | D1: değer `None` | DQN `None` | yeterli veri yok |
| `[2]` | D2 doğru | 32,01 / 32,04, std 0,3 (ana deneyin değerleri) | anlamlı fark yok |
| `[3]` | D2 yanlış, D3 doğru | 35 / 32 | RL daha iyi |
| `[4]` | D2 yanlış, D3 yanlış | 30 / 32 | Rastgele üretim daha iyi |
| `[5]` | std boş (`None or 0.0`) | 32,05 / 32,0, std yok | gürültü 0, RL daha iyi |

## Sonuç

26 white box test case'inin tamamı geçti (8 Aralık 2026). Tüm test paketi: `docs/std_test_dokumani.md`.
