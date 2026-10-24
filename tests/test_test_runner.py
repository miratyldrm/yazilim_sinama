import pytest

from app.models.test_runner import TestRunner

SOURCE = """
def sign(x):
    if x > 0:
        return 1
    if x < 0:
        return -1
    return 0
"""


@pytest.fixture(scope="module")
def runner():
    return TestRunner(timeout=60)


def test_full_coverage(runner):
    tests = (
        "from target import sign\n"
        "def test_pos(): assert sign(5) == 1\n"
        "def test_neg(): assert sign(-2) == -1\n"
        "def test_zero(): assert sign(0) == 0\n"
    )
    r = runner.run(SOURCE, tests)
    assert r.compiled and not r.timed_out
    assert (r.passed, r.failed) == (3, 0)
    assert r.line_coverage == pytest.approx(100.0)
    assert r.branch_coverage == pytest.approx(100.0)


def test_partial_coverage_and_failure(runner):
    tests = (
        "from target import sign\n"
        "def test_pos(): assert sign(5) == 1\n"
        "def test_wrong(): assert sign(5) == 0\n"
    )
    r = runner.run(SOURCE, tests)
    assert (r.passed, r.failed) == (1, 1)
    assert r.pass_rate == pytest.approx(0.5)
    assert 0 < r.line_coverage < 100
    assert 0 < r.branch_coverage < 100


def test_syntax_error_is_not_run(runner):
    r = runner.run(SOURCE, "def test_x(:\n    pass\n")
    assert not r.compiled
    assert r.total == 0
    assert "SyntaxError" in r.message


def test_timeout(runner):
    slow = TestRunner(timeout=3)
    r = slow.run(SOURCE, "def test_loop():\n    while True: pass\n")
    assert r.timed_out


# ---------------------------------------------------------------- Hafta 4

def test_per_test_results(runner):
    tests = (
        "import pytest\n"
        "from target import sign\n"
        "def test_pos(): assert sign(5) == 1\n"
        "def test_wrong(): assert sign(5) == 0\n"
        "@pytest.mark.skip(reason='atla')\n"
        "def test_skip(): pass\n"
        "@pytest.fixture\n"
        "def bozuk(): raise RuntimeError('fixture')\n"
        "def test_err(bozuk): pass\n"
    )
    r = runner.run(SOURCE, tests)
    outcomes = {c.name: c.outcome for c in r.test_cases}
    assert outcomes == {"test_pos": "passed", "test_wrong": "failed",
                        "test_skip": "skipped", "test_err": "error"}
    assert (r.passed, r.failed, r.skipped, r.errors) == (1, 1, 1, 1)
    wrong = next(c for c in r.test_cases if c.name == "test_wrong")
    assert "assert 1 == 0" in wrong.message


def test_missing_lines_and_branches(runner):
    r = runner.run(SOURCE, "from target import sign\ndef test_pos(): assert sign(5) == 1\n")
    # SOURCE: 2 def, 3 if x>0, 4 return 1, 5 if x<0, 6 return -1, 7 return 0
    assert r.missing_lines == [5, 6, 7]
    assert (3, 5) in r.missing_branches
    assert 4 in r.executed_lines


def test_function_coverage(runner):
    source = SOURCE + "\n\ndef unused():\n    return 42\n"
    r = runner.run(source, "from target import sign\ndef test_zero(): assert sign(0) == 0\n")
    fns = {f.name: f for f in r.functions}
    assert set(fns) == {"sign", "unused"}
    assert fns["unused"].line_coverage == 0
    assert 0 < fns["sign"].line_coverage < 100
    assert fns["sign"].branch_coverage == pytest.approx(50.0)


def test_package_module(runner):
    tests = "from pkg.sub.mod import sign\ndef test_neg(): assert sign(-1) == -1\n"
    r = runner.run(SOURCE, tests, module_name="pkg.sub.mod")
    assert r.passed == 1
    assert r.line_coverage is not None and r.line_coverage > 0


def test_no_tests_collected(runner):
    r = runner.run(SOURCE, "from target import sign\n")
    assert r.compiled and r.total == 0
    assert r.exit_code == 5
    assert "test bulunamadi" in r.message


def test_import_error_in_tests(runner):
    r = runner.run(SOURCE, "from target import yok\ndef test_x(): pass\n")
    assert r.errors == 1 and r.passed == 0


def test_branch_disabled():
    r = TestRunner(timeout=60, branch=False).run(SOURCE, "from target import sign\ndef test_p(): assert sign(1)\n")
    assert r.line_coverage is not None
    assert r.branch_coverage is None and r.num_branches == 0


def test_defaults_from_config(tmp_path):
    from app.core.config import ConfigManager

    ConfigManager.reset()
    try:
        cfg = ConfigManager(tmp_path / "config.json")
        cfg.set("runner.timeout", 7)
        cfg.set("runner.branch", False)
        r = TestRunner()
        assert (r.timeout, r.branch) == (7, False)
        assert TestRunner(timeout=3).timeout == 3
    finally:
        ConfigManager.reset()


def test_summary_is_flat(runner):
    r = runner.run(SOURCE, "from target import sign\ndef test_p(): assert sign(1) == 1\n")
    s = r.summary()
    assert all(not isinstance(v, (list, dict)) for v in s.values())
    assert s["total"] == 1
