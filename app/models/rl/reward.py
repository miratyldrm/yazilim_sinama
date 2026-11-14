"""Odul fonksiyonu (US3): bir adimin odulu, o adimda kazanilan kapsam ile
adimin sonucuna gore verilen ceza / bonuslarin toplamidir.

    odul = line_weight * satir_kazanci + branch_weight * dal_kazanci
           - step_cost - (sonuca gore ceza) + (tam kapsamda full_bonus)

Kazancin olcegi ``normalize`` ile secilir:
  total    yeni kapsanan / moduldeki tum satirlar (Hafta 6). Buyuk modulde cok kucuk
  missing  yeni kapsanan / bolum basinda eksik olan satirlar: "kalan isin ne kadari bitti"
  count    yeni kapsanan satir sayisi / ``count_scale`` (en cok 1): modul boyutundan bagimsiz
"""
from __future__ import annotations

from dataclasses import dataclass, fields


@dataclass(frozen=True)
class RewardConfig:
    normalize: str = "total"            # "total", "missing" veya "count"
    count_scale: int = 10               # normalize="count": bu kadar yeni satir / dal = 1.0
    line_weight: float = 1.0
    branch_weight: float = 1.0
    step_cost: float = 0.01             # her adimda
    no_gain_penalty: float = 0.0        # cagri calisti ama yeni kapsam yok
    duplicate_penalty: float = 0.0      # ayni girdi ikinci kez uretildi
    error_penalty: float = 0.0          # zaman asimi veya surec cokmesi
    full_bonus: float = 0.0             # tam satir ve dal kapsami

    def __post_init__(self) -> None:
        if self.normalize not in ("total", "missing", "count"):
            raise ValueError(f"normalize: {self.normalize!r}")


PRESETS: dict[str, RewardConfig] = {
    # Hafta 6'daki odul
    "coverage": RewardConfig(),
    "missing": RewardConfig(normalize="missing"),
    "count": RewardConfig(normalize="count"),
    # olcek + ise yaramayan adimlara ceza + tam kapsama bonus
    "shaped": RewardConfig(normalize="count", no_gain_penalty=0.02, duplicate_penalty=0.05,
                           error_penalty=0.1, full_bonus=0.5),
    # shaped, dal kapsami agirlikli
    "branch": RewardConfig(normalize="count", line_weight=0.5, branch_weight=1.5,
                           no_gain_penalty=0.02, duplicate_penalty=0.05, error_penalty=0.1,
                           full_bonus=0.5),
}


def resolve(reward: RewardConfig | str | dict | None) -> RewardConfig:
    """Hazir ayar adi, alan sozlugu (config.json) veya RewardConfig kabul eder."""
    if reward is None:
        return PRESETS["coverage"]
    if isinstance(reward, RewardConfig):
        return reward
    if isinstance(reward, str):
        if reward not in PRESETS:
            raise ValueError(f"odul ayari yok: {reward!r} ({', '.join(PRESETS)})")
        return PRESETS[reward]
    unknown = set(reward) - {f.name for f in fields(RewardConfig)}
    if unknown:
        raise ValueError(f"bilinmeyen odul alani: {', '.join(sorted(unknown))}")
    return RewardConfig(**reward)


@dataclass(frozen=True)
class Progress:
    """Bir adimin kapsam uzerindeki etkisi (satir ve dal icin ayri)."""
    new: int            # bu adimda yeni kapsanan
    total: int          # modulde toplam
    missing_at_reset: int

    def gain(self, cfg: RewardConfig) -> float:
        if not self.new:
            return 0.0
        if cfg.normalize == "count":
            return min(1.0, self.new / cfg.count_scale)
        base = self.missing_at_reset if cfg.normalize == "missing" else self.total
        return self.new / base if base else 0.0


def compute(cfg: RewardConfig, lines: Progress, branches: Progress, outcome: str,
            full_coverage: bool) -> float:
    """``outcome``: "gain", "no_gain", "duplicate" veya "error" (env.OUTCOMES)."""
    reward = cfg.line_weight * lines.gain(cfg) + cfg.branch_weight * branches.gain(cfg) - cfg.step_cost
    reward -= {"no_gain": cfg.no_gain_penalty, "duplicate": cfg.duplicate_penalty,
               "error": cfg.error_penalty}.get(outcome, 0.0)
    if full_coverage:
        reward += cfg.full_bonus
    return reward
