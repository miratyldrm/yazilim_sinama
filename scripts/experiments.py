"""Hafta 8 (US6): TestGenEval ana deneyleri.

TestGenEval orneklerinden sandbox'a yuklenebilenler (calistirilabilir alt kume) iki gruba
ayrilir: gelistirme (dev split'i ve odul ayarinda kullanilan TestGenEvalLite ornekleri)
egitimde, kalan test ornekleri yalnizca olcumde kullanilir. Her seed icin bir DQN
egitilir; ajan, rastgele uretim ve yalnizca import ayni test orneklerinde TestRunner ile
(pytest + coverage.py, istenirse mutation) olculur.

Hafta 9: ``--external`` ile egitim yapilmaz; TestGenEval'de egitilmis ajanlar
(``dqn_TestGenEval_s<seed>.zip``) dis test veri setinin kullanilabilir orneklerinin hepsinde
ayni duzende (import, rastgele, DQN; ayni seed'ler, mutation) olculur.

    python scripts/experiments.py
    python scripts/experiments.py --seeds 3 --timesteps 20000 --no-mutation
    python scripts/experiments.py --external HumanEval
    python scripts/experiments.py --branch-features --tag dal --no-mutation
    python scripts/experiments.py --external HumanEval --tag dal --no-mutation
    python scripts/experiments.py --project "../sinama odev 3 labirent"

Cikti (<veri_seti>: TestGenEval veya --external ile verilen):
    runs/experiments/usable_<veri_seti>.json    alt kume ve elenme nedenleri
    runs/experiments/<veri_seti>_runs.csv       ornek x politika x seed
    runs/experiments/<veri_seti>_summary.csv    politika basina ortalama (seed'ler arasi std)
    runs/models/dqn_TestGenEval_s<seed>.zip

``--tag dal``: cikti ve model adlarina ``_dal`` eklenir (ana deneyin dosyalari korunur);
``--branch-features``: gozleme dal kosulu ozellikleri (env.BRANCH_FEATURES). Dis testte
ortam modele gore kurulur.

``--project KLASOR``: ``--external`` gibi, ama ornekler bir projenin .py dosyalaridir
(data_loader.load_project; dosyalar kendi projelerinin importlarini kullanir). Deney adi
klasorun adidir.

Deney Raporu ekrani ayni dosyalari ``docs/results`` altinda da arar; repoya eklenen kopya oradadir.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import ConfigManager  # noqa: E402
from app.models.data_loader import CodeSample, load_dataset, load_project  # noqa: E402
from app.models.rl.agent import (  # noqa: E402
    as_policy, generate_for_dataset, load_agent, train_dqn, usable_samples, uses_branch_features)  # noqa: E402
from app.models.rl.env import TestGenEnv, render_tests  # noqa: E402
from app.models.test_runner import TestRunner, aggregate  # noqa: E402

DATASET = "TestGenEval"
METRICS = ("compile_rate", "pass_rate", "line_coverage", "branch_coverage", "mutation_score",
           "full_coverage", "tests", "steps", "duration")


def split(usable: list[CodeSample]) -> tuple[list[CodeSample], list[CodeSample]]:
    """Gelistirme: dev split'i + TestGenEvalLite'ta bulunanlar (odul ayari onlarla yapildi)."""
    lite = {s.meta.get("instance_id") for s in load_dataset("TestGenEvalLite")}
    dev = [s for s in usable if s.split == "dev" or s.meta.get("instance_id") in lite]
    return dev, [s for s in usable if s not in dev]


def import_only(runner: TestRunner, samples: list[CodeSample]) -> list[dict]:
    rows = []
    for s in samples:
        module = s.module_name.replace(".", "_")
        run = runner.run(s.code, render_tests(module, []), module, s.meta.get("paths", ()))
        rows.append(_row(s, run, steps=0))
    return rows


def _row(sample: CodeSample, run, steps: int, dropped: int = 0) -> dict:
    return {"id": sample.id, "repo": sample.meta.get("repo"), "steps": steps, "dropped": dropped,
            "full_coverage": int((run.line_coverage or 0) >= 100)} | run.summary()


def summarize_policy(rows: list[dict]) -> dict:
    """Once seed basina ortalama, sonra seed'lerin ortalamasi ve std'si."""
    by_seed = collections.defaultdict(list)
    for r in rows:
        by_seed[r["seed"]].append(r)
    per_seed = []
    for seed_rows in by_seed.values():
        a = aggregate([_Run(r) for r in seed_rows])
        a["full_coverage"] = sum(r["full_coverage"] for r in seed_rows)
        a["tests"] = statistics.mean(r["total"] for r in seed_rows)
        a["steps"] = statistics.mean(r["steps"] for r in seed_rows)
        per_seed.append(a)
    out = {"samples": len(next(iter(by_seed.values()))), "seeds": len(per_seed)}
    for m in METRICS:
        values = [a[m] for a in per_seed if a[m] is not None]
        out[m] = statistics.mean(values) if values else None
        out[f"{m}_std"] = statistics.pstdev(values) if len(values) > 1 else None
    return out


class _Run:
    """CSV satirini aggregate()'in bekledigi RunResult alanlarina uyarlar."""
    def __init__(self, row: dict) -> None:
        self.__dict__.update(row)


def main() -> None:
    cfg = ConfigManager()
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--timesteps", type=int, default=cfg.get("rl.total_timesteps"))
    ap.add_argument("--limit", type=int, default=None, help="TestGenEval'den okunacak ornek (deneme icin)")
    ap.add_argument("--no-mutation", action="store_true")
    ap.add_argument("--external", metavar="VERI_SETI", default=None,
                    help="egitim yapma; TestGenEval ajanlarini bu veri setinde olc (ör. HumanEval)")
    ap.add_argument("--project", metavar="KLASOR", default=None,
                    help="egitim yapma; TestGenEval ajanlarini bu projenin dosyalarinda olc")
    ap.add_argument("--branch-features", action="store_true", help="gozleme dal kosulu ozellikleri")
    ap.add_argument("--tag", default="", help="cikti ve model adlarina eklenir (ör. dal)")
    args = ap.parse_args()

    tag = f"_{args.tag}" if args.tag else ""
    project = Path(args.project).resolve() if args.project else None
    external = args.external or (project.name.replace(" ", "_") if project else None)
    name = (external or DATASET) + tag
    out_dir = cfg.path("paths.runs_dir") / "experiments"
    out_dir.mkdir(parents=True, exist_ok=True)
    samples = load_project(project) if project else load_dataset(external or DATASET, limit=args.limit)
    env = TestGenEnv(samples, seed=0)
    runner = TestRunner(mutation=not args.no_mutation)
    rows: list[dict] = []
    try:
        usable = usable_samples(env, samples)
        dev, test = ([], usable) if external else split(usable)
        reasons = collections.Counter(v.split(":", 1)[-1].strip()[:70] for v in env.unusable.values())
        (out_dir / f"usable_{name}.json").write_text(json.dumps({
            "total": len(samples), "usable": len(usable),
            "dev": [s.id for s in dev], "test": [s.id for s in test],
            "repos": collections.Counter(s.meta.get("repo") for s in usable),
            "unusable_reasons": reasons.most_common(),
        }, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"{name}: {len(samples)} ornek, {len(usable)} kullanilabilir "
              f"(gelistirme {len(dev)}, test {len(test)})", flush=True)

        rows += [r | {"policy": "import", "seed": 0} for r in import_only(runner, test)]
        for seed in range(args.seeds):
            path = cfg.path("paths.models_dir") / f"dqn_{DATASET}{tag}_s{seed}"
            if external:
                model = load_agent(path.with_suffix(".zip"))
            else:
                train_env = TestGenEnv(dev, seed=seed, branch_features=args.branch_features)
                result = train_dqn(dev, args.timesteps, seed=seed, save_path=path, env=train_env)
                model = result.model
                train_env.close()
                print(f"seed {seed}: {result.timesteps} adim, {len(result.history)} bolum, "
                      f"{result.duration:.0f} sn", flush=True)
            env.close()
            env = TestGenEnv(samples, seed=0, branch_features=uses_branch_features(model))
            for label, policy in (("dqn", as_policy(model)), ("rastgele", None)):
                # ayni seed: iki politika ayni ornek sirasini ve deger akisini gorur
                for g in generate_for_dataset(env, test, policy, 1000 * seed, runner):
                    sample = next(s for s in test if s.id == g.sample_id)
                    rows.append(_row(sample, g.run, g.episode.steps, g.dropped)
                                | {"policy": label, "seed": seed})
            _print_summary(rows)
    finally:
        env.close()

    fields = ["policy", "seed"] + [k for k in rows[0] if k not in ("policy", "seed")]
    with (out_dir / f"{name}_runs.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    summary = [{"policy": p} | summarize_policy([r for r in rows if r["policy"] == p])
               for p in ("import", "rastgele", "dqn")]
    with (out_dir / f"{name}_summary.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)
    print(f"\nCSV: {(out_dir / f'{name}_summary.csv').relative_to(ROOT)}")


def _print_summary(rows: list[dict]) -> None:
    for p in ("import", "rastgele", "dqn"):
        s = summarize_policy([r for r in rows if r["policy"] == p])
        print(f"  {p:9} n={s['samples']:3d} seed={s['seeds']} derleme={_num(100 * s['compile_rate'])}% "
              f"gecen={_num(100 * (s['pass_rate'] or 0))}% satir={_num(s['line_coverage'])}% "
              f"(std {_num(s['line_coverage_std'], '.2f')}) dal={_num(s['branch_coverage'])}% "
              f"mut={_num(s['mutation_score'])}% tam={_num(s['full_coverage'], '.1f')} "
              f"test={_num(s['tests'], '.1f')} adim={_num(s['steps'], '.1f')}", flush=True)


def _num(value: float | None, fmt: str = "5.1f") -> str:
    return "-" if value is None else format(value, fmt)


if __name__ == "__main__":
    main()
