import pytest

from testgen.runner.test_runner import TestRunner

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
