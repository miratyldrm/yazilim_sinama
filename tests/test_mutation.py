import ast

import pytest

from app.models import mutation as mut
from app.models.test_runner import RunResult, TestRunner, aggregate

SOURCE = """
def sign(x):
    if x > 0:
        return 1
    if x < 0:
        return -1
    return 0
"""

FULL_TESTS = (
    "from target import sign\n"
    "def test_pos(): assert sign(5) == 1\n"
    "def test_neg(): assert sign(-2) == -1\n"
    "def test_zero(): assert sign(0) == 0\n"
)


def _ops(source: str) -> set[tuple[str, str, str]]:
    return {(m.operator, m.original, m.replacement) for m, _ in mut.generate_mutants(source)}


# ------------------------------------------------------------------ uretim

def test_operators():
    source = (
        "def f(a, b):\n"
        "    if a and not b:\n"
        "        return a + b\n"
        "    for i in range(3):\n"
        "        if i == 2:\n"
        "            break\n"
        "    return 'x' if a is None else True\n"
    )
    ops = _ops(source)
    assert ("boolop", "and", "or") in ops
    assert ("not", "not", "") in ops
    assert ("binop", "+", "-") in ops
    assert ("compare", "==", "!=") in ops
    assert ("compare", "is", "is not") in ops
    assert ("loop", "break", "continue") in ops
    assert ("number", "3", "4") in ops
    assert ("string", "'x'", "'XXxXX'") in ops
    assert ("bool", "True", "False") in ops
    assert ("return", "return a + b", "return None") in ops


def test_every_mutant_compiles_and_differs():
    mutants = mut.generate_mutants(SOURCE)
    original = ast.unparse(ast.parse(SOURCE))
    assert len(mutants) == 10
    for m, code in mutants:
        compile(code, "target.py", "exec")
        assert code != original, m


def test_skips_docstrings_annotations_and_none_returns():
    source = (
        'def f(x: int = 0) -> str:\n'
        '    """belge"""\n'
        '    return None\n'
    )
    # Yalnizca varsayilan deger (0) mutasyona ugrar
    assert _ops(source) == {("number", "0", "1")}


def test_mutant_line_numbers():
    lines = {m.line for m, _ in mut.generate_mutants(SOURCE)}
    assert lines == {3, 4, 5, 6, 7}


def test_select_is_deterministic():
    mutants = mut.generate_mutants(SOURCE)
    a = [m.id for m, _ in mut.select(mutants, 4, seed=1)]
    b = [m.id for m, _ in mut.select(mutants, 4, seed=1)]
    assert a == b == sorted(a) and len(a) == 4
    assert mut.select(mutants, None) == mutants


def test_score():
    r = mut.MutationResult(mutants=[
        mut.Mutant(0, 1, "number", "0", "1", status=mut.KILLED),
        mut.Mutant(1, 1, "number", "0", "1", status=mut.TIMEOUT),
        mut.Mutant(2, 1, "number", "0", "1", status=mut.SURVIVED),
        mut.Mutant(3, 1, "number", "0", "1", status=mut.NO_COVERAGE),
    ])
    assert r.total == 4
    assert r.score == pytest.approx(50.0)
    assert mut.MutationResult().score is None


# ------------------------------------------------------------------ TestRunner

@pytest.fixture(scope="module")
def runner():
    return TestRunner(timeout=60, mutation=True, max_mutants=None)


def test_strong_tests_kill_more(runner):
    strong = runner.run(SOURCE, FULL_TESTS)
    weak = runner.run(SOURCE, "from target import sign\ndef test_pos(): assert sign(5)\n")
    assert strong.mutants_total == weak.mutants_total == 10
    # x > 1 mutanti (sign(1) test edilmiyor) hayatta kalir
    assert strong.mutation_score == pytest.approx(90.0)
    survivor = next(m for m in strong.mutants if not m.detected)
    assert (survivor.line, survivor.original, survivor.replacement) == (3, "0", "1")
    assert weak.mutation_score < strong.mutation_score
    # Zayif testte 5-7. satirlar (6 mutant) calismiyor; calistirilmadan survived sayilir
    assert weak.mutants_no_coverage == 6
    assert weak.mutants_killed + weak.mutants_survived == weak.mutants_total


def test_failing_tests_are_deselected(runner):
    tests = FULL_TESTS + "class TestX:\n    def test_wrong(self): assert sign(1) == 0\n"
    r = runner.run(SOURCE, tests)
    assert r.failed == 1
    wrong = next(c for c in r.test_cases if c.outcome == "failed")
    assert wrong.nodeid == "test_generated.py::TestX::test_wrong"
    # Kalan test her mutanti "oldurseydi" skor 100 olurdu
    assert r.mutation_score == pytest.approx(90.0)


def test_infinite_loop_mutant_times_out():
    source = (
        "def count(n):\n"
        "    i = 0\n"
        "    while i < n:\n"
        "        i += 1\n"
        "    return i\n"
    )
    tests = "from target import count\ndef test_c(): assert count(3) == 3\n"
    r = TestRunner(timeout=60, mutation=True).run(source, tests)
    # i -= 1 mutanti hic bitmez
    assert r.mutants_timeout >= 1
    assert r.mutants_killed >= r.mutants_timeout


def test_no_passing_tests_skips_mutation(runner):
    r = runner.run(SOURCE, "from target import sign\ndef test_w(): assert sign(1) == 0\n")
    assert r.mutation_score is None and r.mutants_total == 0
    assert "mutation" in r.message


def test_mutation_disabled_by_default():
    r = TestRunner(timeout=60).run(SOURCE, FULL_TESTS)
    assert r.mutation_score is None and r.mutants == []


def test_test_time_is_smaller_than_duration(runner):
    r = TestRunner(timeout=60).run(SOURCE, FULL_TESTS)
    assert 0 <= r.test_time < r.duration
    assert r.test_time == pytest.approx(sum(c.duration for c in r.test_cases))


def test_summary_is_flat_with_mutation(runner):
    s = runner.run(SOURCE, FULL_TESTS).summary()
    assert "mutants" not in s
    assert s["mutation_score"] == pytest.approx(90.0)


# ------------------------------------------------------------------ aggregate

def test_aggregate_compile_rate():
    results = [
        RunResult(compiled=True, passed=2, line_coverage=100.0, mutation_score=80.0, duration=1.0),
        RunResult(compiled=True, passed=1, failed=1, line_coverage=50.0, duration=2.0),
        RunResult(compiled=False),
        RunResult(compiled=False),
    ]
    a = aggregate(results)
    assert a["runs"] == 4
    assert a["compile_rate"] == pytest.approx(0.5)
    assert a["pass_rate"] == pytest.approx(0.75)
    assert a["line_coverage"] == pytest.approx(75.0)
    assert a["mutation_score"] == pytest.approx(80.0)
    assert a["branch_coverage"] is None
    assert a["duration"] == pytest.approx(1.5)
    assert aggregate([])["compile_rate"] is None
