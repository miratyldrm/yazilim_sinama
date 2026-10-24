"""US2: radon ile kod metrikleri (10+ metrik)."""
from __future__ import annotations

from dataclasses import asdict, dataclass

from radon.complexity import cc_visit
from radon.metrics import h_visit, mi_visit
from radon.raw import analyze


@dataclass
class CodeMetrics:
    # Ham metrikler
    loc: int
    lloc: int
    sloc: int
    comments: int
    multi: int
    blank: int
    # Cyclomatic complexity
    cc_total: int
    cc_avg: float
    cc_max: int
    block_count: int
    # Maintainability index
    mi: float
    # Halstead
    h1: int
    h2: int
    N1: int
    N2: int
    vocabulary: int
    length: int
    volume: float
    difficulty: float
    effort: float
    time: float
    bugs: float

    def as_dict(self) -> dict[str, float]:
        return asdict(self)


# Arayüzde gösterilecek Türkçe etiketler
METRIC_LABELS: dict[str, str] = {
    "loc": "LOC (toplam satır)",
    "lloc": "LLOC (mantıksal satır)",
    "sloc": "SLOC (kaynak satır)",
    "comments": "Yorum satırı",
    "multi": "Çok satırlı string",
    "blank": "Boş satır",
    "cc_total": "Toplam CC",
    "cc_avg": "Ortalama CC",
    "cc_max": "En yüksek CC",
    "block_count": "Fonksiyon/sınıf bloğu",
    "mi": "Maintainability Index",
    "h1": "Halstead η1 (farklı operatör)",
    "h2": "Halstead η2 (farklı operand)",
    "N1": "Halstead N1 (toplam operatör)",
    "N2": "Halstead N2 (toplam operand)",
    "vocabulary": "Halstead kelime dağarcığı",
    "length": "Halstead uzunluk",
    "volume": "Halstead hacim",
    "difficulty": "Halstead zorluk",
    "effort": "Halstead efor",
    "time": "Halstead süre (sn)",
    "bugs": "Halstead tahmini hata",
}


# Arayüzde metrikler bu gruplar altında listelenir
METRIC_GROUPS: dict[str, list[str]] = {
    "Satır": ["loc", "lloc", "sloc", "comments", "multi", "blank"],
    "Karmaşıklık": ["cc_total", "cc_avg", "cc_max", "block_count", "mi"],
    "Halstead": ["h1", "h2", "N1", "N2", "vocabulary", "length", "volume", "difficulty", "effort", "time", "bugs"],
}


def compute_metrics(source: str) -> CodeMetrics:
    raw = analyze(source)
    blocks = cc_visit(source)
    complexities = [b.complexity for b in blocks]
    halstead = h_visit(source).total

    return CodeMetrics(
        loc=raw.loc,
        lloc=raw.lloc,
        sloc=raw.sloc,
        comments=raw.comments,
        multi=raw.multi,
        blank=raw.blank,
        cc_total=sum(complexities),
        cc_avg=round(sum(complexities) / len(complexities), 2) if complexities else 0.0,
        cc_max=max(complexities, default=0),
        block_count=len(blocks),
        mi=round(mi_visit(source, multi=True), 2),
        h1=halstead.h1,
        h2=halstead.h2,
        N1=halstead.N1,
        N2=halstead.N2,
        vocabulary=halstead.vocabulary,
        length=halstead.length,
        volume=round(halstead.volume, 2),
        difficulty=round(halstead.difficulty, 2),
        effort=round(halstead.effort, 2),
        time=round(halstead.time, 2),
        bugs=round(halstead.bugs, 4),
    )


def per_function_complexity(source: str) -> list[tuple[str, int, str]]:
    """(blok adı, CC, radon derecesi A-F) listesi."""
    from radon.complexity import cc_rank

    return [(b.fullname, b.complexity, cc_rank(b.complexity)) for b in cc_visit(source)]
