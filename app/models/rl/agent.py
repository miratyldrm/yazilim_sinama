"""DQN ajani: TestGenEnv uzerinde Stable-Baselines3 ile egitim ve bolum calistirma.

    result = train_dqn(samples, total_timesteps=20_000)
    result.model.save(...)            # save_path verilirse kendiliginden kaydedilir
    log = run_episode(env, as_policy(result.model), sample)
    gen = generate_tests(env, sample, as_policy(result.model))     # gen.run: TestRunner olcumu

Arayuz (QThread) icin: ``on_episode`` her bolum sonunda EpisodeLog ile cagrilir,
``should_stop`` True dondurdugunde egitim o adimda kesilir.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np

from app.core.config import ConfigManager
from app.core.logger import get_logger
from app.models.data_loader import CodeSample
from app.models.rl.env import EpisodeLog, TestGenEnv, render_tests
from app.models.test_runner import RunResult, TestRunner

log = get_logger(__name__)

# Gozlem -> eylem. None: rastgele politika
Policy = Callable[[np.ndarray], int]


@dataclass
class TrainResult:
    model: object                           # stable_baselines3.DQN
    history: list[EpisodeLog] = field(default_factory=list)
    timesteps: int = 0
    duration: float = 0.0
    path: Path | None = None                # kaydedildiyse .zip dosyasi


def train_dqn(samples: list[CodeSample], total_timesteps: int | None = None, seed: int | None = None,
              save_path: str | Path | None = None,
              on_episode: Callable[[EpisodeLog], None] | None = None,
              should_stop: Callable[[], bool] | None = None,
              env: TestGenEnv | None = None, reward=None, **dqn_kwargs) -> TrainResult:
    """Verilmeyen hiperparametreler config'teki rl.* degerlerinden alinir; ``dqn_kwargs``
    dogrudan stable_baselines3.DQN'e gider. ``reward``: bkz. TestGenEnv."""
    # torch'un yuklenmesi birkac saniye surer; yalnizca ihtiyac olunca import edilir
    from stable_baselines3 import DQN
    from stable_baselines3.common.callbacks import BaseCallback

    cfg = ConfigManager()
    seed = cfg.get("rl.seed") if seed is None else seed
    total_timesteps = cfg.get("rl.total_timesteps") if total_timesteps is None else total_timesteps
    own_env = env is None
    env = env or TestGenEnv(samples, seed=seed, reward=reward)
    history: list[EpisodeLog] = []

    class _Episodes(BaseCallback):
        def _on_step(self) -> bool:
            for info in self.locals["infos"]:
                if "episode_log" in info:
                    history.append(info["episode_log"])
                    if on_episode:
                        on_episode(info["episode_log"])
            return not (should_stop and should_stop())

    params = dict(
        learning_rate=cfg.get("rl.learning_rate"), gamma=cfg.get("rl.gamma"),
        buffer_size=cfg.get("rl.buffer_size"), batch_size=cfg.get("rl.batch_size"),
        learning_starts=min(cfg.get("rl.learning_starts"), total_timesteps // 4),
        target_update_interval=cfg.get("rl.target_update_interval"),
        exploration_fraction=cfg.get("rl.exploration_fraction"),
        exploration_final_eps=cfg.get("rl.exploration_final_eps"),
        policy_kwargs={"net_arch": cfg.get("rl.net_arch")},
        device="cpu",   # ag kucuk; GPU'ya kopyalama maliyeti kazancindan buyuk
    ) | dqn_kwargs
    model = DQN("MlpPolicy", env, seed=seed, verbose=0, **params)

    start = time.perf_counter()
    try:
        model.learn(total_timesteps=total_timesteps, callback=_Episodes())
    finally:
        if own_env:
            env.close()
    result = TrainResult(model, history, model.num_timesteps, time.perf_counter() - start)
    if save_path is not None:
        result.path = Path(save_path).with_suffix(".zip")
        result.path.parent.mkdir(parents=True, exist_ok=True)
        model.save(result.path)
    last = history[-50:]
    log.info("DQN egitimi: %d adim, %d bolum, %.0f sn, son %d bolum ort. odul %.3f",
             result.timesteps, len(history), result.duration, len(last),
             sum(e.reward for e in last) / len(last) if last else 0.0)
    return result


def load_agent(path: str | Path):
    from stable_baselines3 import DQN

    return DQN.load(Path(path), device="cpu")


def uses_branch_features(model) -> bool:
    """Model dal kosulu ozellikleriyle mi egitildi? Ortam ayni gozlemle kurulmali:
    ``TestGenEnv(..., branch_features=uses_branch_features(model))``."""
    from app.models.rl.env import OBS_DIM_BRANCH

    return model.observation_space.shape[0] == OBS_DIM_BRANCH


def as_policy(model) -> Policy:
    """Egitilmis modelin acgozlu (epsilon'suz) politikasi."""
    def policy(obs: np.ndarray) -> int:
        action, _ = model.predict(obs, deterministic=True)
        return int(action)
    return policy


def run_episode(env: TestGenEnv, policy: Policy | None = None, sample: CodeSample | None = None,
                seed: int | None = None) -> EpisodeLog:
    """Bir bolumu sonuna kadar oynatir. Uretilen testler ``env.tests`` / ``env.tests_code()``
    ile okunur. ``policy=None``: her adimda rastgele strateji."""
    obs, _ = env.reset(seed=seed, options={"sample": sample})
    if seed is not None:
        env.action_space.seed(seed)
    done = False
    while not done:
        action = env.action_space.sample() if policy is None else policy(obs)
        obs, _, terminated, truncated, _ = env.step(action)
        done = terminated or truncated
    return env.episode_log()


def evaluate(env: TestGenEnv, samples: list[CodeSample], policy: Policy | None = None,
             seed: int = 0) -> list[EpisodeLog]:
    """Her ornek icin bir bolum oynatir; kullanilamayan ornekler atlanir. Ayni ``seed`` ile
    farkli politikalar ayni rastgele deger akisini gorur."""
    logs = []
    for i, sample in enumerate(samples):
        try:
            logs.append(run_episode(env, policy, sample, seed=seed + i))
        except ValueError:
            continue
    return logs


def usable_samples(env: TestGenEnv, samples: list[CodeSample]) -> list[CodeSample]:
    """Sandbox'a yuklenebilen ve cagrilabilir fonksiyonu olan ornekler (US6 alt kumesi).
    Elenenlerin nedeni ``env.unusable`` icinde kalir."""
    usable = []
    for sample in samples:
        try:
            env.reset(options={"sample": sample})
        except ValueError:
            continue
        usable.append(sample)
    return usable


def summarize(logs: list[EpisodeLog]) -> dict:
    """Bolumlerin ortalamasi: kapsam (0-100), test ve adim sayisi, odul."""
    def mean(values: list[float]) -> float | None:
        return sum(values) / len(values) if values else None

    return {
        "episodes": len(logs),
        "line_coverage": mean([e.line_coverage for e in logs]),
        "branch_coverage": mean([e.branch_coverage for e in logs if e.branch_coverage is not None]),
        "base_line_coverage": mean([e.base_line_coverage for e in logs]),
        "full_coverage": sum(e.line_coverage >= 100.0 for e in logs),
        "tests": mean([e.tests for e in logs]),
        "steps": mean([e.steps for e in logs]),
        "reward": mean([e.reward for e in logs]),
    }


# ---------------------------------------------------------------- US3: cover rate

@dataclass
class GenerationResult:
    sample_id: str
    tests_code: str                 # pytest dosyasi
    episode: EpisodeLog             # uretim sirasindaki (sandbox) olcum
    run: RunResult                  # ayni testlerin TestRunner ile olcumu: raporlanan cover rate
    dropped: int = 0                # yeniden calistirildiginda gecmedigi icin cikarilan test


def generate_tests(env: TestGenEnv, sample: CodeSample, policy: Policy | None = None,
                   seed: int | None = None, runner: TestRunner | None = None) -> GenerationResult:
    """Bir ornek icin test uretir ve cover rate'i TestRunner ile olcer (US3).

    Beklenen degerler uretim anindaki davranistan alindigi icin, surecten surece degisen
    sonuclar (kume sirasi, rastgelelik) yeniden calistirmada kalabilir; kalan testler
    paketten cikarilir ve olcum tekrarlanir.
    """
    runner = runner or TestRunner()
    episode = run_episode(env, policy, sample, seed)
    tests, module = list(env.tests), env.module_name
    code = render_tests(module, tests)
    run = runner.run(sample.code, code, module, sample.meta.get("paths", ()))
    broken = {c.name for c in run.test_cases if c.outcome in ("failed", "error")}
    kept = [t for i, t in enumerate(tests, 1) if f"test_{t.function}_{i}" not in broken]
    if broken and len(kept) < len(tests):
        code = render_tests(module, kept)
        run = runner.run(sample.code, code, module, sample.meta.get("paths", ()))
    return GenerationResult(sample.id, code, episode, run, dropped=len(tests) - len(kept))


def generate_for_dataset(env: TestGenEnv, samples: list[CodeSample], policy: Policy | None = None,
                         seed: int = 0, runner: TestRunner | None = None,
                         on_result: Callable[[GenerationResult], None] | None = None,
                         ) -> list[GenerationResult]:
    """Her kullanilabilir ornek icin ``generate_tests``; toplu ozet icin
    ``test_runner.aggregate([g.run for g in results])``."""
    runner = runner or TestRunner()
    results = []
    for i, sample in enumerate(samples):
        try:
            result = generate_tests(env, sample, policy, seed + i, runner)
        except ValueError:
            continue
        results.append(result)
        if on_result:
            on_result(result)
    return results
