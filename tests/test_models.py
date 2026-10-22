import json

import pytest

from app.models.call_graph import build_call_graph, graph_summary
from app.models.data_loader import available_datasets, load_dataset
from app.models.metrics import METRIC_LABELS, compute_metrics

SAMPLE = '''
def helper(x):
    return x * 2


def fact(n):
    if n <= 1:
        return 1
    return n * fact(n - 1)


class Calc:
    def __init__(self):
        self.total = 0

    def add(self, x):
        self.total += helper(x)
        return self._log()

    def _log(self):
        print(self.total)
        return self.total


def main():
    c = Calc()
    c.add(3)
    return fact(5)
'''


def test_call_graph_edges():
    g = build_call_graph(SAMPLE)
    assert g.has_edge("main", "Calc.__init__")
    assert g.has_edge("main", "fact")
    assert g.has_edge("fact", "fact")
    assert g.has_edge("Calc.add", "helper")
    assert g.has_edge("Calc.add", "Calc._log")
    assert "print" not in g


def test_call_graph_external_and_summary():
    g = build_call_graph(SAMPLE, include_external=True)
    assert g.has_edge("Calc._log", "print")
    summary = graph_summary(g)
    assert summary["fonksiyon_sayisi"] == 6
    assert summary["ozyinelemeli"] == 1


def test_metrics_at_least_10():
    m = compute_metrics(SAMPLE).as_dict()
    assert len(m) >= 10
    assert set(m) == set(METRIC_LABELS)
    assert m["block_count"] >= 5
    assert m["cc_max"] >= 2
    assert 0 <= m["mi"] <= 100


def test_data_loader_roundtrip(tmp_path):
    rows = [{"id": i, "dataset": "HumanEval", "code": f"def f{i}(): pass"} for i in range(3)]
    (tmp_path / "HumanEval.jsonl").write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")

    assert available_datasets(tmp_path) == ["HumanEval"]
    samples = load_dataset("HumanEval", tmp_path, limit=2)
    assert [s.id for s in samples] == ["0", "1"]
    assert samples[0].tests is None


def test_data_loader_missing(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_dataset("TestGenEval", tmp_path)
