import pytest

from app.models.data_loader import CodeSample
from app.models.rl.agent import (as_policy, evaluate, load_agent, run_episode, summarize, train_dqn,
                                 usable_samples)
from app.models.rl.env import EpisodeLog, TestGenEnv
from app.models.rl.inputs import STRATEGIES
from app.models.rl.sandbox import Sandbox

SIGN = """
def sign(x: int):
    if x > 0:
        return 1
    if x < 0:
        return -1
    return 0
"""
SAMPLES = [CodeSample(id="test/sign", dataset="test", code=SIGN, module_name="sign")]


@pytest.fixture(scope="module")
def env():
    with Sandbox(call_timeout=1.0) as sandbox:
        yield TestGenEnv(SAMPLES, max_steps=8, patience=4, seed=0, sandbox=sandbox)


def test_run_episode_with_fixed_policy(env):
    order = iter([STRATEGIES.index(s) for s in ("one", "negative", "zero")])
    log = run_episode(env, lambda obs: next(order), SAMPLES[0])
    assert (log.steps, log.tests, log.line_coverage) == (3, 3, 100.0)
    assert len(env.tests) == 3


def test_random_episode_is_reproducible(env):
    a = run_episode(env, None, SAMPLES[0], seed=5)
    b = run_episode(env, None, SAMPLES[0], seed=5)
    assert a == b and 1 <= a.steps <= 8


def test_evaluate_skips_unusable_and_summarize(env):
    broken = CodeSample(id="test/bozuk", dataset="test", code="def f(:\n")
    logs = evaluate(env, [broken, SAMPLES[0], SAMPLES[0]], seed=1)
    assert len(logs) == 2
    s = summarize(logs)
    assert s["episodes"] == 2 and 0 < s["line_coverage"] <= 100
    assert s["base_line_coverage"] == pytest.approx(100 / 6)
    assert summarize([EpisodeLog("x", line_coverage=50.0)])["branch_coverage"] is None
    assert summarize([])["line_coverage"] is None


def test_usable_samples_filters_and_keeps_reason(env):
    broken = CodeSample(id="test/bozuk", dataset="test", code="def f(:\n")
    classes = CodeSample(id="test/sinif", dataset="test", code="class A:\n    def f(self):\n        return 1\n")
    assert usable_samples(env, [broken, SAMPLES[0], classes]) == [SAMPLES[0]]
    assert {"test/bozuk", "test/sinif"} <= set(env.unusable)


def test_train_dqn_callbacks_save_and_load(env, tmp_path):
    episodes = []
    result = train_dqn(SAMPLES, total_timesteps=300, seed=0, save_path=tmp_path / "ajan",
                       on_episode=episodes.append, env=env)
    assert result.timesteps == 300
    assert result.history == episodes and len(episodes) > 10
    assert result.path == tmp_path / "ajan.zip" and result.path.exists()

    policy = as_policy(load_agent(result.path))
    log = run_episode(env, policy, SAMPLES[0], seed=0)
    assert log.steps >= 1 and all(0 <= a < len(STRATEGIES) for a in log.actions)


def test_train_dqn_can_be_stopped(env):
    episodes = []
    result = train_dqn(SAMPLES, total_timesteps=5000, seed=0, on_episode=episodes.append,
                       should_stop=lambda: len(episodes) >= 3, env=env)
    assert result.timesteps < 200 and result.path is None
