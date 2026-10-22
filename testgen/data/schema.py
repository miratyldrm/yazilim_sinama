"""Dort veri seti icin ortak kayit formati.

Her veri seti ``data/processed/<dataset>.jsonl`` dosyasina, satir basina bir
``CodeSample`` olacak sekilde yazilir. Arayuz, metrik ve RL tarafi yalnizca bu
formati okur; ham veri setlerinin farkli alan adlari burada sabitlenir.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Iterable, Iterator

DATASETS = ("testgenevallite", "testgeneval", "humaneval", "python_code_small")

# Veri setlerinin projedeki rolleri (roadmap: Hemen Yapilacaklar #4)
DATASET_ROLES = {
    "testgenevallite": "gelistirme",
    "testgeneval": "ana deney",
    "humaneval": "dis test",
    "python_code_small": "dis test",
}


@dataclass
class CodeSample:
    id: str                       # veri seti icinde benzersiz, orn. "humaneval/HumanEval_0"
    dataset: str                  # DATASETS icinden biri
    split: str                    # "test", "dev" veya "all"
    module_name: str              # test edilen kaynagin import adi
    source: str                   # test edilecek Python kodu
    reference_tests: str = ""     # veri setindeki hazir testler (pytest uyumlu), yoksa ""
    entry_point: str | None = None
    standalone: bool = True       # True: kaynak + test tek basina calistirilabilir
    meta: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "CodeSample":
        return cls(**d)


def write_jsonl(samples: Iterable[CodeSample], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8") as f:
        for s in samples:
            f.write(s.to_json() + "\n")
            n += 1
    return n


def read_jsonl(path: Path) -> Iterator[CodeSample]:
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield CodeSample.from_dict(json.loads(line))
