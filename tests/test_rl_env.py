import numpy as np
import pytest

from app.models.data_loader import CodeSample
from app.models.rl.env import (
    BRANCH_FEATURES, OBS_DIM, OBS_DIM_BRANCH, GeneratedTest, TestGenEnv, branch_conditions, render_tests,
)
from app.models.rl.inputs import STRATEGIES
from app.models.rl.sandbox import Sandbox, SandboxError
from app.models.test_runner import TestRunner

SIGN = """
def sign(x: int):
    if x > 0:
        return 1
    if x < 0:
        return -1
    return 0
"""

MIXED = """
def ratio(a: int, b: int):
    return a / b


def label(n: int):
    print("yan etki")
    if n == 7:
        return "yedi"
    return {"n": n}


def spin(n: int):
    while n != 3:
        pass
    return n
"""

A = {name: i for i, name in enumerate(STRATEGIES)}


def _sample(code: str, name: str = "sign", **kw) -> CodeSample:
    return CodeSample(id=f"test/{name}", dataset="test", code=code, module_name=name, **kw)


@pytest.fixture(scope="module")
def sandbox():
    with Sandbox(call_timeout=1.0) as sb:
        yield sb


@pytest.fixture
def env(sandbox):
    return TestGenEnv([_sample(SIGN)], max_steps=10, patience=4, seed=0, sandbox=sandbox)


# ------------------------------------------------------------------ sandbox

def test_sandbox_accumulates_coverage(sandbox):
    info = sandbox.load(SIGN, "sign")
    assert info.statements == {2, 3, 4, 5, 6, 7}
    assert info.branches == {(3, 4), (3, 5), (5, 6), (5, 7)}
    assert info.executed_lines == {2} and not info.executed_branches

    first = sandbox.call("sign", (5,))
    assert (first.status, first.value_repr, first.literal) == ("return", "1", True)
    assert first.executed_lines == {2, 3, 4}
    second = sandbox.call("sign", (0,))
    assert second.executed_lines == {2, 3, 4, 5, 7}
    assert second.executed_branches == {(3, 4), (3, 5), (5, 7)}

    # yeniden yukleme kapsami sifirlar
    assert sandbox.load(SIGN, "sign").executed_lines == {2}


def test_sandbox_exception_and_output(sandbox):
    sandbox.load(MIXED, "mixed")
    r = sandbox.call("ratio", (1, 0))
    assert (r.status, r.exception, r.builtin_exception) == ("raise", "ZeroDivisionError", True)
    assert sandbox.call("label", (7,)).value_repr == "'yedi'"       # print protokolu bozmaz
    assert sandbox.call("label", (1,)).value_type == "dict"


def test_sandbox_recovers_after_timeout(sandbox):
    sandbox.load(MIXED, "mixed")
    before = sandbox.call("ratio", (4, 2))
    assert sandbox.call("spin", (0,)).status == "timeout"
    after = sandbox.call("ratio", (4, 2))       # surec yeniden baslar, modul yeniden yuklenir
    assert after.status == "return" and after.value_repr == "2.0"
    assert after.executed_lines <= before.executed_lines


def test_sandbox_import_error(sandbox):
    with pytest.raises(SandboxError, match="ModuleNotFoundError"):
        sandbox.load("import boyle_bir_modul_yok\n", "bozuk")
    with pytest.raises(SandboxError):
        sandbox.call("f", ())


# ------------------------------------------------------------------ ortam

def test_reset_observation(env):
    obs, info = env.reset()
    assert obs.shape == (OBS_DIM,) and obs.dtype == np.float32
    assert env.observation_space.contains(obs)
    assert info["sample_id"] == "test/sign"
    assert env.line_coverage == pytest.approx(100 / 6)      # yalnizca def satiri
    assert env.branch_coverage == 0.0 and env.tests == []


def test_step_gain_adds_test_and_reward(env):
    env.reset()
    obs, reward, terminated, truncated, info = env.step(A["one"])      # sign(1)
    assert info["outcome"] == "gain" and info["target"] == "sign"
    assert env.observation_space.contains(obs)
    assert reward > 0 and not terminated and not truncated
    assert [(t.args, t.expected, t.new_lines) for t in env.tests] == [((1,), "1", 2)]


def test_repeat_is_duplicate_and_patience_truncates(env):
    env.reset()
    env.step(A["zero"])
    outcomes, truncated = [], False
    while not truncated:
        _, reward, terminated, truncated, info = env.step(A["zero"])
        outcomes.append(info["outcome"])
        assert reward < 0 and not terminated
    assert outcomes == ["duplicate"] * 4
    assert len(env.tests) == 1
    assert info["episode_log"].steps == 5


def test_full_coverage_terminates(env):
    env.reset()
    for action in ("one", "zero"):
        *_, terminated, _, _ = env.step(A[action])
        assert not terminated
    _, _, terminated, truncated, info = env.step(A["negative"])
    assert terminated and not truncated
    log = info["episode_log"]
    assert (log.line_coverage, log.branch_coverage, log.tests, log.steps) == (100.0, 100.0, 3, 3)
    assert log.base_line_coverage == pytest.approx(100 / 6)
    assert log.actions == [A["one"], A["zero"], A["negative"]]


def test_max_steps_truncates(sandbox):
    env = TestGenEnv([_sample(SIGN)], max_steps=2, patience=10, seed=0, sandbox=sandbox)
    env.reset()
    env.step(A["one"])
    *_, terminated, truncated, _ = env.step(A["small"])
    assert truncated and not terminated


def test_generated_tests_pass_with_same_coverage(env):
    """Sandbox'ta olculen kapsam, ayni testler TestRunner ile calistirildiginda da ayni."""
    env.reset()
    for action in ("one", "zero"):
        env.step(A[action])
    result = TestRunner(timeout=60).run(SIGN, env.tests_code(), env.module_name)
    assert (result.passed, result.failed, result.errors) == (2, 0, 0)
    assert result.line_coverage == pytest.approx(env.line_coverage)
    assert result.branch_coverage == pytest.approx(env.branch_coverage)


def test_timeout_is_error_and_episode_continues(sandbox):
    env = TestGenEnv([_sample(MIXED, "mixed", entry_point="spin")], max_steps=5, seed=0, sandbox=sandbox)
    env.reset()
    *_, info = env.step(A["zero"])
    assert info["outcome"] == "error" and env.tests == []
    *_, info = env.step(A["doctest"])       # ornek yok: "small"a duser, yine zaman asimi
    assert info["outcome"] == "error"


def test_unusable_samples_are_skipped(sandbox):
    broken = _sample("import boyle_bir_modul_yok\n\ndef f(x):\n    return x\n", "bozuk")
    empty = _sample("X = 1\n", "bos")
    env = TestGenEnv([broken, empty, _sample(SIGN)], seed=0, sandbox=sandbox)
    for _ in range(3):
        _, info = env.reset()
        assert info["sample_id"] == "test/sign"
    assert set(env.unusable) == {"test/bozuk", "test/bos"}
    with pytest.raises(ValueError, match="fonksiyon yok"):
        env.reset(options={"sample": empty})
    with pytest.raises(ValueError, match="kullanilabilir ornek yok"):
        TestGenEnv([broken], sandbox=sandbox).reset()


def test_untyped_parameter_is_retyped_after_type_error(sandbox):
    code = "def shout(mystery):\n    return mystery.upper()\n"
    env = TestGenEnv([_sample(code, "shout")], max_steps=5, seed=0, sandbox=sandbox)
    env.reset()
    env.step(A["one"])                      # int denenir: AttributeError (yine de satiri kapsar)
    assert env.tests[0].exception == "AttributeError"
    env.step(A["one"])                      # str
    assert env._target.settled


def test_dotted_module_name_is_flattened(sandbox):
    env = TestGenEnv([_sample(SIGN, "pkg.sub.sign")], seed=0, sandbox=sandbox)
    env.reset()
    env.step(A["one"])
    assert env.module_name == "pkg_sub_sign"
    assert "from pkg_sub_sign import sign" in env.tests_code()


# ------------------------------------------------------------------ test dosyasi

def test_render_tests():
    tests = [
        GeneratedTest("f", (1, "a"), "return", "[1, 2]", literal=True, value_type="list"),
        GeneratedTest("f", (2.5,), "return", "0.1", literal=True, value_type="float"),
        GeneratedTest("f", ([],), "return", "[0.5, 1]", literal=True, value_type="list"),
        GeneratedTest("g", (0,), "raise", exception="ValueError", builtin_exception=True),
        GeneratedTest("g", (1,), "raise", exception="CustomError"),
        GeneratedTest("g", (2,), "return", literal=False, value_type="Thing"),
    ]
    code = render_tests("mod", tests)
    compile(code, "test_generated.py", "exec")
    assert "from mod import f, g" in code
    assert "    assert f(1, 'a') == [1, 2]" in code
    assert "    assert f(2.5) == pytest.approx(0.1)" in code
    assert "    assert f([]) == pytest.approx([0.5, 1])" in code
    assert "    with pytest.raises(ValueError):\n        g(0)" in code
    assert "    with pytest.raises(Exception):\n        g(1)" in code
    assert "    assert type(g(2)).__name__ == 'Thing'" in code
    assert code.count("def test_") == 6
    assert render_tests("mod", []) == "import mod  # noqa: F401\n"


# ------------------------------------------------------------------ dal kosulu ozellikleri

COND = """
def f(x, s, lst):
    if x > 10 and x % 2 == 0:
        return 1
    elif x < 0:
        return 2
    if s.startswith("a") or s in ("b", "c"):
        return 3
    if not lst or len(lst) > 3:
        return 4
    if isinstance(x, bool) or x is None:
        return 5
    for item in lst:
        pass
    while x != 0:
        x -= 1
    return 0
"""


def test_branch_conditions():
    found = branch_conditions(COND)
    assert found[3] == {"int_const", "modulo", "zero_neg"}   # x % 2 == 0: sifirla karsilastirma
    assert found[5] == {"zero_neg"}
    assert found[7] == {"str_const", "membership"}
    assert found[9] == {"truthiness", "len", "int_const"}
    assert found[11] == {"type_check", "none"}
    assert found[13] == {"loop"}
    assert found[15] == {"loop", "zero_neg"}


def test_branch_features_observation(sandbox):
    plain = TestGenEnv([_sample(SIGN)], seed=0, sandbox=sandbox)
    env = TestGenEnv([_sample(SIGN)], seed=0, sandbox=sandbox, branch_features=True)
    assert plain.observation_space.shape == (OBS_DIM,)
    assert env.observation_space.shape == (OBS_DIM_BRANCH,)
    obs, _ = env.reset()
    assert env.observation_space.contains(obs)
    extra = dict(zip(BRANCH_FEATURES, obs[OBS_DIM:]))
    assert extra["zero_neg"] == 1.0 and extra["int_const"] == 0.0     # x > 0, x < 0
    assert obs[-1] == 0.0                                              # eksik dal var
    for action in ("one", "zero", "negative"):
        obs, *_ = env.step(A[action])
    assert obs[-1] == 1.0 and not obs[OBS_DIM:-1].any()                # tum dallar kapsandi
