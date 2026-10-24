"""Veri setlerinin indirilmesi ve ortak formata cevrilmesi.

Cikti: data/processed/<veri_seti>.jsonl, app/models/data_loader.py'nin okudugu format
(code, tests, entry_point + TestRunner icin split, module_name, standalone, meta).

Kullanim:
    python scripts/prepare_datasets.py                  # hepsi
    python scripts/prepare_datasets.py HumanEval        # yalnizca biri
    python scripts/prepare_datasets.py --skip-download  # yalnizca donusturme

Kaynaklar:
    HumanEval          github.com/openai/human-eval (164 problem)
    TestGenEvalLite    huggingface.co/datasets/kjain14/testgenevallite (test 160, dev 15)
    TestGenEval        huggingface.co/datasets/kjain14/testgeneval (test 1210, dev 210;
                       3.8 GB'lik train split'i kullanilmiyor ve indirilmiyor)
    67_Python_Code_Small  herkese acik kaynagi yok; .py dosyalari elle
                       data/raw/python_code_small/ altina kopyalanir.
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Callable, Iterable, Iterator

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.models.data_loader import DATASETS, CodeSample, dataset_path  # noqa: E402

RAW_DIR = ROOT / "data" / "raw"

HUMANEVAL_URL = "https://github.com/openai/human-eval/raw/master/data/HumanEval.jsonl.gz"
HF_PARQUET_URL = "https://huggingface.co/datasets/kjain14/{name}/resolve/main/data/{split}-00000-of-00001.parquet"
TESTGENEVAL_SPLITS = ("test", "dev")


def _download(url: str, dest: Path) -> Path:
    if dest.exists() and dest.stat().st_size > 0:
        print(f"  mevcut: {dest.relative_to(ROOT)}")
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"  indiriliyor: {url}")
    tmp = dest.with_suffix(dest.suffix + ".part")
    with requests.get(url, stream=True, timeout=60) as r:
        r.raise_for_status()
        with tmp.open("wb") as f:
            for chunk in r.iter_content(chunk_size=1 << 20):
                f.write(chunk)
    tmp.replace(dest)
    return dest


def write_jsonl(samples: Iterable[CodeSample], path: Path) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", encoding="utf-8") as f:
        for s in samples:
            f.write(json.dumps(asdict(s), ensure_ascii=False) + "\n")
            n += 1
    return n


def _module_name(text: str) -> str:
    name = re.sub(r"\W", "_", text).strip("_").lower()
    return name if name and not name[0].isdigit() else f"m_{name}"


# --------------------------------------------------------------------------- HumanEval

def download_humaneval() -> None:
    _download(HUMANEVAL_URL, RAW_DIR / "humaneval" / "HumanEval.jsonl.gz")


def convert_humaneval() -> Iterator[CodeSample]:
    path = RAW_DIR / "humaneval" / "HumanEval.jsonl.gz"
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            row = json.loads(line)
            mod = _module_name(row["task_id"])
            # HumanEval testleri check(candidate) fonksiyonudur; pytest'in bulabilmesi
            # icin test_ ile baslayan bir sarmalayici eklenir.
            tests = (
                f"from {mod} import *\n\n"
                f"{row['test'].strip()}\n\n\n"
                f"def test_check():\n    check({row['entry_point']})\n"
            )
            yield CodeSample(
                id=f"HumanEval/{mod}",
                dataset="HumanEval",
                code=row["prompt"] + row["canonical_solution"],
                tests=tests,
                entry_point=row["entry_point"],
                split="test",
                module_name=mod,
                meta={"task_id": row["task_id"]},
            )


# --------------------------------------------------------------------------- TestGenEval(Lite)

def _download_testgeneval(hf_name: str) -> None:
    for split in TESTGENEVAL_SPLITS:
        _download(HF_PARQUET_URL.format(name=hf_name, split=split), RAW_DIR / hf_name / f"{split}.parquet")


def _convert_testgeneval(hf_name: str, name: str) -> Iterator[CodeSample]:
    import pandas as pd

    for split in TESTGENEVAL_SPLITS:
        df = pd.read_parquet(RAW_DIR / hf_name / f"{split}.parquet")
        for row in df.itertuples(index=False):
            code_file = row.code_file
            covs = row.baseline_covs if isinstance(row.baseline_covs, dict) else {}
            yield CodeSample(
                id=f"{name}/{row.id}",
                dataset=name,
                code=row.code_src,
                tests=row.test_src,
                split=split,
                module_name=code_file.removesuffix(".py").replace("/", "."),
                # Bu ornekler gercek depolardan (django, sympy ...) alinmistir; testleri
                # calistirmak icin depo ortami gerekir.
                standalone=False,
                meta={
                    "repo": row.repo,
                    "version": row.version,
                    "base_commit": row.base_commit,
                    "instance_id": row.instance_id,
                    "code_file": code_file,
                    "test_file": row.test_file,
                    "local_imports": list(row.local_imports),
                    "baseline_covs": {k: v for k, v in covs.items() if v is not None},
                },
            )


# --------------------------------------------------------------------------- 67_Python_Code_Small

def download_python_code_small() -> None:
    d = RAW_DIR / "python_code_small"
    if not any(d.rglob("*.py")):
        raise FileNotFoundError(
            f"{d.relative_to(ROOT)} bos. 67_Python_Code_Small dosyalarini bu klasore kopyalayin."
        )


def convert_python_code_small() -> Iterator[CodeSample]:
    d = RAW_DIR / "python_code_small"
    files = sorted(p for p in d.rglob("*.py") if not p.name.startswith("test_"))
    for p in files:
        rel = p.relative_to(d)
        mod = _module_name(rel.with_suffix("").as_posix())
        test_file = p.with_name(f"test_{p.name}")
        yield CodeSample(
            id=f"67_Python_Code_Small/{mod}",
            dataset="67_Python_Code_Small",
            code=p.read_text(encoding="utf-8", errors="replace"),
            tests=test_file.read_text(encoding="utf-8") if test_file.exists() else None,
            split="all",
            module_name=mod,
            meta={"path": rel.as_posix()},
        )


# --------------------------------------------------------------------------- CLI

PIPELINES: dict[str, tuple[Callable[[], None], Callable[[], Iterator[CodeSample]]]] = {
    "TestGenEvalLite": (lambda: _download_testgeneval("testgenevallite"),
                        lambda: _convert_testgeneval("testgenevallite", "TestGenEvalLite")),
    "TestGenEval": (lambda: _download_testgeneval("testgeneval"),
                    lambda: _convert_testgeneval("testgeneval", "TestGenEval")),
    "HumanEval": (download_humaneval, convert_humaneval),
    "67_Python_Code_Small": (download_python_code_small, convert_python_code_small),
}


def prepare(name: str, skip_download: bool = False) -> int:
    download, convert = PIPELINES[name]
    if not skip_download:
        download()
    path = dataset_path(name)
    n = write_jsonl(convert(), path)
    print(f"  {name}: {n} ornek -> {path.relative_to(ROOT)}")
    return n


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("datasets", nargs="*", help=", ".join(DATASETS))
    ap.add_argument("--skip-download", action="store_true")
    args = ap.parse_args(argv)
    unknown = set(args.datasets) - set(DATASETS)
    if unknown:
        ap.error(f"bilinmeyen veri seti: {', '.join(sorted(unknown))}")

    failed = []
    for name in args.datasets or DATASETS:
        print(f"[{name}]")
        try:
            prepare(name, args.skip_download)
        except Exception as e:  # bir veri seti digerlerini durdurmasin
            print(f"  HATA: {e}")
            failed.append(name)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
