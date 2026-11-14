import ast
import random

import pytest

from app.models.rl.inputs import STRATEGIES, Kind, Literals, analyze, make_args, make_value

SOURCE = '''
import os
from typing import List, Optional


def clamp(x: int, low: int = 0, high: int = 10) -> int:
    """Sinirla.
    >>> clamp(5)
    Traceback
    >>> clamp(15, 0, 10)
    10
    """
    if x < low:
        return low
    return min(x, high)


def join(words: List[str], sep: Optional[str] = None):
    return (sep or "-").join(words)


def by_example(a, b):
    """
    >>> by_example([1, 2], 'ab')
    3
    """
    return len(a) + len(b)


def by_name(text, numbers, n, mystery):
    return text, numbers, n, mystery


def _private(x):
    return x


def cleanup(path):
    os.remove(path)


def indirect(path):
    return cleanup(path)


def needs_keyword(x, *, key):
    return x
'''


@pytest.fixture(scope="module")
def analysis():
    return analyze(SOURCE)


def _kinds(analysis, name):
    target = next(t for t in analysis[0] if t.name == name)
    return [p.kind for p in target.params]


def test_targets_skip_private_unsafe_and_keyword_only(analysis):
    assert [t.name for t in analysis[0]] == ["clamp", "join", "by_example", "by_name"]


def test_entry_point_selects_single_function():
    targets, _ = analyze(SOURCE, entry_point="_private")
    assert [t.name for t in targets] == ["_private"]


def test_kinds_from_annotations(analysis):
    assert _kinds(analysis, "clamp") == [Kind("int")] * 3
    assert _kinds(analysis, "join") == [Kind("list", (Kind("str"),)), Kind("str", optional=True)]


def test_kinds_from_doctest_and_names(analysis):
    assert _kinds(analysis, "by_example") == [Kind("list", (Kind("int"),)), Kind("str")]
    assert [k.name for k in _kinds(analysis, "by_name")] == ["str", "list", "int", "any"]


def test_doctest_examples_match_parameter_count(analysis):
    clamp = analysis[0][0]
    assert clamp.examples == [(15, 0, 10)]      # clamp(5) eksik argumanli, alinmaz
    assert (clamp.start_line, clamp.end_line) == (6, 15)


def test_literals_exclude_docstrings(analysis):
    lits = analysis[1]
    assert lits.ints == [0, 10]
    assert lits.strs == ["-"]
    assert lits.alphabet == "-"
    assert Literals().alphabet == "abc"


def test_fixed_strategies(analysis):
    clamp, join = analysis[0][0], analysis[0][1]
    rng = random.Random(0)
    assert make_args(clamp, "zero", rng, analysis[1]) == (0, 0, 0)
    assert make_args(clamp, "one", rng, analysis[1]) == (1, 1, 1)
    assert make_args(join, "zero", rng, analysis[1]) == ([], None)
    assert make_args(clamp, "doctest", rng, analysis[1]) == (15, 0, 10)
    assert all(v < 0 for v in make_args(clamp, "negative", rng, analysis[1]))


def test_literal_and_boundary_use_code_constants(analysis):
    clamp, rng = analysis[0][0], random.Random(1)
    for _ in range(20):
        assert set(make_args(clamp, "literal", rng, analysis[1])) <= {0, 10}
        assert set(make_args(clamp, "boundary", rng, analysis[1])) <= {-1, 1, 9, 11}


def test_mutate_changes_one_argument(analysis):
    clamp, rng = analysis[0][0], random.Random(2)
    previous = (5, 0, 10)
    for _ in range(20):
        args = make_args(clamp, "mutate", rng, analysis[1], previous)
        assert sum(a != b for a, b in zip(args, previous)) <= 1
    # onceki girdi ya da docstring ornegi yoksa "small"
    assert len(make_args(analysis[0][1], "mutate", rng, analysis[1])) == 2
    assert len(make_args(analysis[0][1], "doctest", rng, analysis[1])) == 2


def test_same_seed_same_values(analysis):
    for strategy in STRATEGIES:
        a = [make_args(t, strategy, random.Random(7), analysis[1]) for t in analysis[0]]
        b = [make_args(t, strategy, random.Random(7), analysis[1]) for t in analysis[0]]
        assert a == b


@pytest.mark.parametrize("kind", [
    Kind("int"), Kind("float"), Kind("str"), Kind("bool"), Kind("any"),
    Kind("list", (Kind("list", (Kind("int"),)),)), Kind("tuple", (Kind("int"), Kind("str"))),
    Kind("dict", (Kind("str"), Kind("float"))), Kind("dict", (Kind("list"), Kind("int"))),
])
def test_values_are_literals(kind):
    """Uretilen her deger test dosyasina repr ile yazilabilmeli."""
    rng, lits = random.Random(3), Literals(ints=[7], floats=[2.5], strs=["()", "x"])
    for strategy in STRATEGIES[1:9]:
        for _ in range(10):
            value = make_value(kind, strategy, rng, lits)
            assert ast.literal_eval(repr(value)) == value


def test_any_parameter_tries_next_kind(analysis):
    target = analysis[0][3]
    mystery = target.params[3]
    seen = []
    for _ in range(4):
        seen.append(target.resolved(mystery).name)
        target.retype()
    assert seen == ["int", "str", "list", "float"]
    assert target.resolved(target.params[0]).name == "str"      # turu bilinenler degismez
