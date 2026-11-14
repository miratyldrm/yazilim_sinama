import pytest

from app.core.config import ConfigManager
from app.models.data_loader import CodeSample
from app.models.rl.agent import generate_for_dataset, generate_tests
from app.models.rl.env import TestGenEnv
from app.models.rl.inputs import STRATEGIES
from app.models.rl.reward import PRESETS, Progress, RewardConfig, compute, resolve
from app.models.rl.sandbox import Sandbox
from app.models.test_runner import TestRunner, aggregate

SIGN = """
def sign(x: int):
    if x > 0:
        return 1
    if x < 0:
        return -1
    return 0
"""
# Donus degeri surecten surece degisir: uretim anindaki beklenen deger tutmaz
FLAKY = """
import time


def pid(n: int):
    if n > 0:
        return time.perf_counter_ns()
    return 0
"""

A = {name: i for i, name in enumerate(STRATEGIES)}
NONE = Progress(0, 10, 8)


def _sample(code: str = SIGN, name: str = "sign") -> CodeSample:
    return CodeSample(id=f"test/{name}", dataset="test", code=code, module_name=name)


@pytest.fixture(scope="module")
def sandbox():
    with Sandbox(call_timeout=1.0) as sb:
        yield sb


# ------------------------------------------------------------------ odul

@pytest.mark.parametrize("normalize, expected", [("total", 0.2), ("missing", 0.25), ("count", 0.4)])
def test_gain_scale(normalize, expected):
    cfg = RewardConfig(normalize=normalize, count_scale=5, step_cost=0)
    assert Progress(2, 10, 8).gain(cfg) == pytest.approx(expected)
    assert NONE.gain(cfg) == 0.0


def test_count_gain_is_capped_and_empty_base_is_zero():
    assert Progress(50, 100, 80).gain(RewardConfig(normalize="count")) == 1.0
    assert Progress(0, 0, 0).gain(RewardConfig()) == 0.0
    assert Progress(1, 5, 0).gain(RewardConfig(normalize="missing")) == 0.0


def test_compute_weights_and_step_cost():
    cfg = RewardConfig(line_weight=2.0, branch_weight=0.5, step_cost=0.1)
    reward = compute(cfg, Progress(1, 10, 10), Progress(1, 4, 4), "gain", False)
    assert reward == pytest.approx(2.0 * 0.1 + 0.5 * 0.25 - 0.1)


def test_compute_penalties_and_bonus():
    cfg = RewardConfig(step_cost=0.01, no_gain_penalty=0.02, duplicate_penalty=0.05,
                       error_penalty=0.1, full_bonus=0.5)
    assert compute(cfg, NONE, NONE, "no_gain", False) == pytest.approx(-0.03)
    assert compute(cfg, NONE, NONE, "duplicate", False) == pytest.approx(-0.06)
    assert compute(cfg, NONE, NONE, "error", False) == pytest.approx(-0.11)
    assert compute(cfg, NONE, NONE, "gain", True) == pytest.approx(0.49)


def test_resolve():
    assert resolve(None) == PRESETS["coverage"] == RewardConfig()
    assert resolve("shaped") is PRESETS["shaped"]
    assert resolve({"normalize": "count", "full_bonus": 1.0}) == RewardConfig(normalize="count", full_bonus=1.0)
    custom = RewardConfig(step_cost=0.5)
    assert resolve(custom) is custom
    with pytest.raises(ValueError, match="odul ayari yok"):
        resolve("yok")
    with pytest.raises(ValueError, match="bilinmeyen odul alani: bonus"):
        resolve({"bonus": 1})
    with pytest.raises(ValueError, match="normalize"):
        RewardConfig(normalize="yuzde")


def test_env_reward_follows_config(sandbox):
    """sign(1): 6 satirdan 2'si (5 eksikten), 4 daldan 1'i yeni."""
    def first_reward(reward):
        env = TestGenEnv([_sample()], seed=0, sandbox=sandbox, reward=reward)
        env.reset()
        return env.step(A["one"])[1]

    assert first_reward("coverage") == pytest.approx(2 / 6 + 1 / 4 - 0.01)
    assert first_reward("missing") == pytest.approx(2 / 5 + 1 / 4 - 0.01)
    assert first_reward("count") == pytest.approx(2 / 10 + 1 / 10 - 0.01)
    assert first_reward({"normalize": "count", "branch_weight": 0, "step_cost": 0}) == pytest.approx(0.2)


def test_env_penalties_and_full_bonus(sandbox):
    env = TestGenEnv([_sample()], seed=0, sandbox=sandbox, reward="shaped")
    env.reset()
    env.step(A["one"])
    assert env.step(A["one"])[1] == pytest.approx(-0.01 - 0.05)        # ayni girdi
    assert env.step(A["special"])[1] == pytest.approx(-0.01 - 0.02)    # pozitif: yeni kapsam yok
    env.step(A["zero"])
    _, reward, terminated, _, _ = env.step(A["negative"])
    assert terminated
    assert reward == pytest.approx(1 / 10 + 1 / 10 - 0.01 + 0.5)


def test_env_reward_default_from_config(sandbox, tmp_path):
    ConfigManager.reset()
    try:
        ConfigManager(tmp_path / "config.json").set("rl.reward", "branch")
        assert TestGenEnv([_sample()], sandbox=sandbox).reward_config is PRESETS["branch"]
    finally:
        ConfigManager.reset()
    assert TestGenEnv([_sample()], sandbox=sandbox).reward_config == resolve(ConfigManager().get("rl.reward"))


# ------------------------------------------------------------------ US3: cover rate

def _scripted(*names):
    actions = iter([A[n] for n in names])
    return lambda obs: next(actions)


def test_generate_tests_measures_with_test_runner(sandbox):
    env = TestGenEnv([_sample()], seed=0, sandbox=sandbox)
    gen = generate_tests(env, _sample(), _scripted("one", "zero", "negative"), runner=TestRunner(timeout=60))
    assert gen.sample_id == "test/sign" and gen.dropped == 0
    assert gen.tests_code.count("def test_sign_") == 3
    assert (gen.run.passed, gen.run.total) == (3, 3)
    assert gen.run.line_coverage == gen.episode.line_coverage == 100.0
    assert gen.run.branch_coverage == gen.episode.branch_coverage == 100.0


def test_generate_tests_drops_tests_that_fail_on_rerun(sandbox):
    flaky = _sample(FLAKY, "flaky")
    env = TestGenEnv([flaky], max_steps=2, seed=0, sandbox=sandbox)
    gen = generate_tests(env, flaky, _scripted("one", "zero"), runner=TestRunner(timeout=60))
    assert gen.dropped == 1
    assert (gen.run.passed, gen.run.failed, gen.run.total) == (1, 0, 1)
    assert "pid(0) == 0" in gen.tests_code and "pid(1)" not in gen.tests_code
    assert gen.run.line_coverage < gen.episode.line_coverage


def test_generate_tests_without_tests_reports_import_coverage(sandbox):
    code = "def spin(n: int):\n    while True:\n        pass\n"
    sample = _sample(code, "spin")
    env = TestGenEnv([sample], max_steps=1, seed=0, sandbox=sandbox)
    gen = generate_tests(env, sample, _scripted("one"), runner=TestRunner(timeout=60))
    assert gen.run.total == 0 and gen.tests_code.startswith("import spin")
    assert gen.run.line_coverage == pytest.approx(gen.episode.base_line_coverage)


def test_generate_for_dataset_skips_unusable(sandbox):
    broken = _sample("def f(:\n", "bozuk")
    env = TestGenEnv([broken, _sample()], max_steps=3, seed=0, sandbox=sandbox)
    seen = []
    results = generate_for_dataset(env, [broken, _sample()], None, seed=3,
                                   runner=TestRunner(timeout=60), on_result=seen.append)
    assert [g.sample_id for g in results] == ["test/sign"] and seen == results
    assert aggregate([g.run for g in results])["compile_rate"] == 1.0
