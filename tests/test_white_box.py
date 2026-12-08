"""White box testler (#25).

Test case'ler birimin kontrol akışından türetildi: her karar noktasının iki yönü ve
bağımsız yollar (temel yol testi) en az bir kez çalıştırılır. Karar noktaları ve hangi
testin hangi yolu çalıştırdığı ``docs/white_box_testler.md`` içinde.

WB-1  reward.Progress.gain ve reward.compute     pytest
WB-2  TestGenEnv.step (bitiş koşulları)          pytest
WB-3  TrainingView (bölüm ekleme, durum)         pytest-qt
WB-4  experiment_report.verdict                  pytest
"""
from __future__ import annotations

import pytest

from app.models import experiment_report as er
from app.models.data_loader import CodeSample
from app.models.rl import reward as rw
from app.models.rl.env import TestGenEnv
from app.models.rl.inputs import STRATEGIES
from app.models.rl.sandbox import Sandbox
from app.views.training_view import TrainingView

A = {name: i for i, name in enumerate(STRATEGIES)}

# ------------------------------------------------------------------ WB-1: ödül
# gain:    D1 not new · D2 normalize == "count" · D3 normalize == "missing" · D4 base == 0
# compute: D5 outcome cezası (gain / no_gain / duplicate / error) · D6 full_coverage


@pytest.mark.parametrize("path, new, total, missing, normalize, expected", [
    ("D1 doğru: yeni kapsam yok", 0, 10, 5, "count", 0.0),
    ("D2 doğru, sınır altında", 4, 100, 50, "count", 0.4),
    ("D2 doğru, 1.0'da kesilir", 25, 100, 50, "count", 1.0),
    ("D3 doğru: eksiklere oran", 5, 100, 20, "missing", 0.25),
    ("D3 yanlış: tüme oran", 5, 100, 20, "total", 0.05),
    ("D4 doğru: taban 0", 3, 0, 0, "total", 0.0),
])
def test_wb1_gain_yollari(path, new, total, missing, normalize, expected):
    cfg = rw.RewardConfig(normalize=normalize)
    assert rw.Progress(new, total, missing).gain(cfg) == pytest.approx(expected), path


SHAPED = rw.RewardConfig(normalize="count", line_weight=1.0, branch_weight=2.0, step_cost=0.01,
                         no_gain_penalty=0.02, duplicate_penalty=0.05, error_penalty=0.1,
                         full_bonus=0.5)


@pytest.mark.parametrize("outcome, full, expected", [
    ("gain", False, 0.2 + 2 * 0.1 - 0.01),          # D5: sözlükte yok, ceza 0
    ("gain", True, 0.2 + 2 * 0.1 - 0.01 + 0.5),     # D6 doğru
    ("no_gain", False, -0.01 - 0.02),
    ("duplicate", False, -0.01 - 0.05),
    ("error", False, -0.01 - 0.1),
])
def test_wb1_compute_yollari(outcome, full, expected):
    gained = outcome == "gain"
    lines = rw.Progress(2 if gained else 0, 10, 10)
    branches = rw.Progress(1 if gained else 0, 4, 4)
    assert rw.compute(SHAPED, lines, branches, outcome, full) == pytest.approx(expected)


def test_wb1_gecersiz_normalize_reddedilir():
    with pytest.raises(ValueError):
        rw.RewardConfig(normalize="yok")


# ------------------------------------------------------------------ WB-2: TestGenEnv.step
# D1 outcome == "gain" (sayaç sıfırlanır / artar)
# D2 terminated: tüm satır ve dallar kapsandı
# D3 truncated = not terminated and (D3a steps >= max_steps or D3b streak >= patience)
# D4 terminated or truncated: info'ya episode_log eklenir

SIGN = """
def sign(x: int):
    if x > 0:
        return 1
    if x < 0:
        return -1
    return 0
"""
IDENT = "def ident(x: int):\n    return x\n"


def _sample(code: str, name: str) -> CodeSample:
    return CodeSample(id=f"test/{name}", dataset="test", code=code, module_name=name)


@pytest.fixture(scope="module")
def sandbox():
    with Sandbox(call_timeout=1.0) as sb:
        yield sb


def _env(sandbox, code=SIGN, name="sign", max_steps=10, patience=3):
    env = TestGenEnv([_sample(code, name)], max_steps=max_steps, patience=patience, seed=0,
                     sandbox=sandbox)
    env.reset()
    return env


def test_wb2_kazanc_bolum_devam(sandbox):
    """D1 doğru, D2 yanlış, D3 yanlış, D4 yanlış."""
    env = _env(sandbox)
    _, _, terminated, truncated, info = env.step(A["one"])
    assert info["outcome"] == "gain" and env._streak == 0
    assert not terminated and not truncated and "episode_log" not in info


def test_wb2_kazancsiz_adimlar_sabirla_kesilir(sandbox):
    """D1 yanlış (sayaç artar); D3b sabır dolunca doğru, D4 doğru."""
    env = _env(sandbox, patience=2)
    env.step(A["one"])                                   # sign(1): kazanç
    _, _, _, truncated, info = env.step(A["small"])      # sign(2..10): aynı satırlar
    assert info["outcome"] == "no_gain" and env._streak == 1 and not truncated
    _, _, terminated, truncated, info = env.step(A["small"])
    assert env._streak == 2 and truncated and not terminated
    assert info["episode_log"].steps == 3


def test_wb2_adim_siniri_kazanirken_de_keser(sandbox):
    """D1 doğru ama D3a doğru: sabır dolmadan adım sınırında kesilir."""
    env = _env(sandbox, max_steps=2, patience=10)
    env.step(A["one"])
    _, _, terminated, truncated, info = env.step(A["negative"])
    assert info["outcome"] == "gain"
    assert truncated and not terminated and "episode_log" in info


def test_wb2_tam_kapsam_adim_siniriyla_ayni_anda(sandbox):
    """D2 doğru ve D3a doğru: kısa devre nedeniyle truncated yanlış kalır."""
    env = _env(sandbox, code=IDENT, name="ident", max_steps=1)
    _, _, terminated, truncated, info = env.step(A["one"])
    assert terminated and not truncated
    assert info["episode_log"].line_coverage == 100.0
    assert env.branch_coverage is None                  # dal yoksa D2'nin dal koşulu 0 >= 0


# ------------------------------------------------------------------ WB-3: TrainingView (pytest-qt)
# add_episode: D1 branch >= 0 · D2 ilerleme min(100, ...) · D3 max(total, 1) · D4 dal ortalaması None
# _on_start:   D5 veri seti seçili mi
# set_running: D6 running · D7 not running and count() > 0


@pytest.fixture
def view(qtbot):
    v = TrainingView()
    qtbot.addWidget(v)
    return v


def test_wb3_dal_yoksa_kart_tire_gosterir(view):
    """D1 yanlış, D4 doğru."""
    view.add_episode(0.2, 40.0, -1.0, 10, 100)
    assert view.branches == [] and view.cards["branch"].value_label.text() == "–"
    view.add_episode(0.4, 60.0, 30.0, 20, 100)           # D1 doğru, D4 yanlış
    assert view.branches == [30.0] and view.cards["branch"].value_label.text() == "30.0"


def test_wb3_ilerleme_sinirlari(view):
    """D2: 100'de kesilir; D3: toplam 0 ise sıfıra bölme olmaz."""
    view.add_episode(0.0, 0.0, -1.0, 1500, 1000)
    assert view.progress.value() == 100
    view.add_episode(0.0, 0.0, -1.0, 0, 0)
    assert view.progress.value() == 0


def test_wb3_baslat_sinyali_yalnizca_veri_seti_varken(view, qtbot):
    """D5 yanlış: sinyal yok; D5 doğru: veri seti ve adım sayısıyla sinyal."""
    view.set_datasets([])
    with qtbot.assertNotEmitted(view.start_requested):
        view._on_start()
    view.set_datasets(["HumanEval"])
    view.steps_box.setValue(2000)
    with qtbot.waitSignal(view.start_requested, timeout=1000) as blocker:
        view.start_button.click()
    assert blocker.args == ["HumanEval", 2000]


def test_wb3_calisma_durumu_dugmeleri(view):
    """D6 doğru: geçmiş silinir, başlat kapalı; D7: veri seti yoksa durunca da kapalı kalır."""
    view.set_datasets(["HumanEval"])
    view.add_episode(0.1, 10.0, 5.0, 50, 100)
    view.set_running(True)
    assert view.rewards == [] and view.progress.value() == 0
    assert not view.start_button.isEnabled() and view.stop_button.isEnabled()
    assert not view.dataset_box.isEnabled()
    view.set_running(False)
    assert view.start_button.isEnabled() and not view.stop_button.isEnabled()
    view.set_datasets([])
    view.set_running(False)
    assert not view.start_button.isEnabled()


# ------------------------------------------------------------------ WB-4: verdict
# D1 RL / rastgele satırı veya değeri eksik · D2 |fark| <= gürültü · D3 fark > 0
# std alanı boşsa (None) gürültü 0 kabul edilir.

def _rows(rl: float | None, rnd: float | None, rl_std=0.3, rnd_std=0.1) -> list[dict]:
    return [{"policy": "dqn", "line_coverage": rl, "line_coverage_std": rl_std},
            {"policy": "rastgele", "line_coverage": rnd, "line_coverage_std": rnd_std}]


@pytest.mark.parametrize("rows, expected", [
    ([], "yeterli veri yok"),                                       # D1: satır yok
    (_rows(None, 32.0), "yeterli veri yok"),                        # D1: değer yok
    (_rows(32.01, 32.04), "anlamlı fark yok"),                      # D2 doğru (gerçek deney)
    (_rows(35.0, 32.0), "RL daha iyi"),                             # D2 yanlış, D3 doğru
    (_rows(30.0, 32.0), "Rastgele üretim daha iyi"),                # D2 yanlış, D3 yanlış
    (_rows(32.05, 32.0, None, None), "RL daha iyi"),                # std yok: gürültü 0
])
def test_wb4_hukum_yollari(rows, expected):
    assert expected in er.verdict(rows)
