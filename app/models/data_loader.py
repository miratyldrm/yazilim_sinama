"""Veri yükleyici: 4 veri setini ortak formatta okur.

Ortak format (data/processed/<veri_seti>.jsonl, her satır bir örnek):
    {"id": str, "dataset": str, "code": str, "tests": str | null, "entry_point": str | null}
İsteğe bağlı alanlar (TestRunner için): split, module_name, standalone, meta.

Veri setlerini indirip bu formata çevirmek Kişi A'nın işi (scripts/prepare_datasets.py).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

# Veri seti adı -> projedeki rolü
DATASETS: dict[str, str] = {
    "TestGenEvalLite": "geliştirme",
    "TestGenEval": "ana deney",
    "HumanEval": "dış test",
    "67_Python_Code_Small": "dış test",
}


@dataclass
class CodeSample:
    id: str
    dataset: str
    code: str
    tests: str | None = None
    entry_point: str | None = None
    split: str = "all"                # "test", "dev" veya "all"
    module_name: str = "target"       # test edilen kodun import adı
    standalone: bool = True           # False: örnek gerçek bir depoya bağlı, tek başına çalışmaz
    meta: dict = field(default_factory=dict)


def dataset_path(name: str, base_dir: Path = PROCESSED_DIR) -> Path:
    return base_dir / f"{name}.jsonl"


def available_datasets(base_dir: Path = PROCESSED_DIR) -> list[str]:
    return [name for name in DATASETS if dataset_path(name, base_dir).exists()]


def load_dataset(name: str, base_dir: Path = PROCESSED_DIR, limit: int | None = None) -> list[CodeSample]:
    path = dataset_path(name, base_dir)
    if not path.exists():
        raise FileNotFoundError(f"{name} bulunamadı: {path}")

    samples: list[CodeSample] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            samples.append(CodeSample(
                id=str(row["id"]),
                dataset=row.get("dataset", name),
                code=row["code"],
                tests=row.get("tests"),
                entry_point=row.get("entry_point"),
                split=row.get("split", "all"),
                module_name=row.get("module_name", "target"),
                standalone=row.get("standalone", True),
                meta=row.get("meta") or {},
            ))
            if limit is not None and len(samples) >= limit:
                break
    return samples


def import_root(path: str | Path) -> Path:
    """Dosyanın import kökü: ``__init__.py`` içermeyen ilk üst klasör. ``proje/src/maze.py``
    (src bir paket) için ``proje``; böylece dosyanın ``from src.x import`` ve ``import config``
    gibi importları çözülür."""
    root = Path(path).resolve().parent
    while (root / "__init__.py").exists() and root.parent != root:
        root = root.parent
    return root


def load_source_file(path: str | Path) -> CodeSample:
    """Kullanıcının arayüzden seçtiği tek bir .py dosyası. RL için ``meta["paths"]``:
    sandbox ve TestRunner'ın import yoluna eklenen proje kökü."""
    p = Path(path).resolve()
    root = import_root(p)
    module = p.relative_to(root).with_suffix("").as_posix().replace("/", ".")
    return CodeSample(id=module, dataset="dosya", code=p.read_text(encoding="utf-8"),
                      module_name=module, meta={"paths": [str(root)], "file": str(p)})


# Proje taramasında atlanan klasörler
_SKIP_DIRS = {"tests", "test", "venv", "env", "build", "dist", "node_modules", "site-packages"}


def project_files(root: str | Path) -> list[Path]:
    """Bir projedeki test edilecek .py dosyaları (test dosyaları, sanal ortamlar, gizli ve
    derleme klasörleri hariç)."""
    root = Path(root).resolve()
    files = []
    for p in sorted(root.rglob("*.py")):
        parts = p.relative_to(root).parts
        if any(d.startswith((".", "_")) or d.lower() in _SKIP_DIRS for d in parts[:-1]):
            continue
        if p.name.startswith("test_") or p.name.endswith("_test.py") or p.name == "conftest.py":
            continue
        files.append(p)
    return files


def load_project(root: str | Path) -> list[CodeSample]:
    """Projedeki her .py dosyası bir örnek (bkz. ``load_source_file``)."""
    samples = []
    for p in project_files(root):
        try:
            samples.append(load_source_file(p))
        except (OSError, UnicodeDecodeError):
            continue
    return samples
