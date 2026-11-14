"""RL ortami icin girdi uretimi: test edilecek fonksiyonlarin imzasi ve
ajanin sectigi stratejiye gore arguman degerleri.

Ajan dogrudan deger secmez (eylem uzayi sonsuz olurdu); STRATEGIES icinden bir
strateji secer, deger o stratejiye ve parametrenin turune gore uretilir.

Parametre turu sirasiyla tip ipucundan, docstring'deki ``>>> f(...)``
orneklerinden, varsayilan degerden ve parametre adindan cikarilir; hicbiri
yoksa "any" kalir ve ortam TypeError aldikca siradaki turu dener (``Target.retype``).
"""
from __future__ import annotations

import ast
import random
import re
from dataclasses import dataclass, field

# Ajanin eylemleri; sira modelin cikis katmaniyla eslesir, sona eklenebilir ama degistirilemez
STRATEGIES = (
    "doctest",   # docstring'deki ornek cagri
    "zero",      # 0, "", [], False
    "one",       # 1, tek karakter, tek elemanli liste
    "small",     # kucuk rastgele degerler
    "negative",  # negatif sayilar; metinde bosluk / buyuk harf / rakam
    "large",     # buyuk sayilar, uzun metin ve listeler
    "literal",   # koddaki sabitler
    "boundary",  # koddaki sabitlerin bir eksigi / fazlasi
    "special",   # kare, asal, palindrom, tekrarli ve sirali degerler
    "mixed",     # her parametre icin ayri rastgele strateji
    "mutate",    # kapsam kazandiran onceki girdinin kucuk degisimi
)
_BASIC = STRATEGIES[1:9]

KINDS = ("int", "float", "str", "bool", "list", "dict", "any")
# "any" parametre icin denenecek turler
_ANY_ORDER = ("int", "str", "list", "float")

# Dosya sistemi veya surec uzerinde yan etkisi olabilecek moduller: bunlardan gelen bir adi
# (dogrudan ya da modul icindeki baska bir fonksiyon uzerinden) kullanan fonksiyonlar rastgele
# girdiyle cagrilmaz
_UNSAFE_MODULES = {"os", "shutil", "subprocess", "socket", "signal", "ctypes", "pathlib",
                   "tempfile", "multiprocessing", "sys", "io", "glob", "importlib"}
_UNSAFE_BUILTINS = {"open", "exec", "eval", "__import__", "input", "exit", "quit", "breakpoint"}

_NAME_HINTS = (
    ("str", re.compile(r"^(s|s\d|str\d?|string|text|txt|word|words?_?str|sentence|message|msg|name|"
                       r"char|ch|c|prefix|suffix|substring|pattern|date|file_name|brackets|paren_string)$")),
    ("list", re.compile(r"^(l|l\d|lst\d?|list\d?|arr|array|nums|numbers|values|items|xs|data|"
                        r"words|strings|grid|matrix|operand|operator|q|grades)$")),
    ("int", re.compile(r"^(n|m|k|x|y|z|a|b|i|j|p|num\d?|number|count|limit|size|length|base|"
                       r"value|decimal|shift|capacity|threshold|delimeter)$")),
)


@dataclass(frozen=True)
class Kind:
    name: str                               # KINDS'ten biri veya "tuple"
    args: tuple[Kind, ...] = ()             # list: eleman turu; dict: anahtar, deger; tuple: elemanlar
    optional: bool = False                  # Optional[X]: "zero" stratejisinde None

    @property
    def elem(self) -> Kind:
        return self.args[0] if self.args else Kind("int")


@dataclass
class Param:
    name: str
    kind: Kind


@dataclass
class Target:
    name: str
    params: list[Param]
    start_line: int
    end_line: int
    examples: list[tuple] = field(default_factory=list)     # docstring'deki ornek argumanlar
    settled: bool = False       # bir cagri hatasiz dondu: "any" parametrelerin turu tuttu
    _retypes: int = 0

    def retype(self) -> None:
        """Turu bilinmeyen ("any") parametreler icin siradaki ture gecer."""
        self._retypes += 1

    def resolved(self, param: Param) -> Kind:
        if param.kind.name != "any":
            return param.kind
        return Kind(_ANY_ORDER[self._retypes % len(_ANY_ORDER)])


@dataclass
class Literals:
    """Koddaki sabitler: "literal" ve "boundary" stratejileri ile metin alfabesi icin."""
    ints: list[int] = field(default_factory=list)
    floats: list[float] = field(default_factory=list)
    strs: list[str] = field(default_factory=list)

    @property
    def alphabet(self) -> str:
        chars = sorted({c for s in self.strs for c in s})
        return "".join(chars) or "abc"


# ---------------------------------------------------------------- kod analizi

def analyze(source: str, entry_point: str | None = None) -> tuple[list[Target], Literals]:
    """Cagrilabilecek fonksiyonlari ve koddaki sabitleri dondurur.

    ``entry_point`` verilirse yalnizca o fonksiyon, yoksa modul seviyesindeki
    ``_`` ile baslamayan fonksiyonlar hedef alinir. Zorunlu yalnizca-anahtar
    parametresi olan, ``async`` veya guvenli olmayan fonksiyonlar atlanir.
    """
    tree = ast.parse(source)
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    unsafe = _unsafe_functions(tree, functions)
    targets = []
    for name, node in functions.items():
        if entry_point is not None and name != entry_point:
            continue
        if entry_point is None and name.startswith("_"):
            continue
        if name in unsafe or any(d is None for d in node.args.kw_defaults):
            continue
        examples = _doctest_examples(node)
        args = node.args.posonlyargs + node.args.args
        first_default = len(args) - len(node.args.defaults)
        params = []
        for i, arg in enumerate(args):
            default = node.args.defaults[i - first_default] if i >= first_default else None
            params.append(Param(arg.arg, _infer_kind(arg, default, [e[i] for e in examples if i < len(e)])))
        examples = [e for e in examples if len(e) == len(params)]
        targets.append(Target(name, params, node.lineno, node.end_lineno or node.lineno, examples))
    return targets, _literals(tree)


def _unsafe_functions(tree: ast.Module, functions: dict[str, ast.FunctionDef]) -> set[str]:
    risky = set(_UNSAFE_BUILTINS)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            risky |= {(a.asname or a.name).split(".")[0] for a in node.names
                      if a.name.split(".")[0] in _UNSAFE_MODULES}
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[0] in _UNSAFE_MODULES:
            risky |= {a.asname or a.name for a in node.names}
    used = {name: {n.id for n in ast.walk(fn) if isinstance(n, ast.Name)} for name, fn in functions.items()}
    unsafe = {name for name, names in used.items() if names & risky}
    # Guvenli olmayan bir fonksiyonu cagiran da guvenli degildir
    changed = True
    while changed:
        changed = False
        for name, names in used.items():
            if name not in unsafe and names & unsafe:
                unsafe.add(name)
                changed = True
    return unsafe


def _doctest_examples(node: ast.FunctionDef) -> list[tuple]:
    """Docstring'deki ``>>> f(1, [2])`` satirlarindan sabit arguman demetleri."""
    examples = []
    for line in (ast.get_docstring(node) or "").splitlines():
        line = line.strip()
        if not line.startswith(">>>"):
            continue
        try:
            expr = ast.parse(line[3:].strip(), mode="eval").body
        except SyntaxError:
            continue
        for call in ast.walk(expr):
            if (isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
                    and call.func.id == node.name and not call.keywords):
                try:
                    examples.append(tuple(ast.literal_eval(a) for a in call.args))
                except (ValueError, SyntaxError):
                    pass
    return examples


def _infer_kind(arg: ast.arg, default: ast.expr | None, example_values: list) -> Kind:
    if arg.annotation is not None:
        kind = _kind_from_annotation(arg.annotation)
        if kind.name != "any":
            return kind
    for value in example_values:
        if value is not None:
            return _kind_from_value(value)
    if isinstance(default, ast.Constant) and default.value is not None:
        return _kind_from_value(default.value)
    for name, pattern in _NAME_HINTS:
        if pattern.match(arg.arg.lower()):
            return Kind(name)
    return Kind("any")


def _kind_from_annotation(node: ast.expr) -> Kind:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):     # "List[int]"
        try:
            return _kind_from_annotation(ast.parse(node.value, mode="eval").body)
        except SyntaxError:
            return Kind("any")
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):      # int | None
        sides = [node.left, node.right]
        rest = [s for s in sides if not (isinstance(s, ast.Constant) and s.value is None)]
        kind = _kind_from_annotation(rest[0]) if rest else Kind("any")
        return Kind(kind.name, kind.args, optional=len(rest) < 2)
    base, args = node, []
    if isinstance(node, ast.Subscript):
        base = node.value
        args = list(node.slice.elts) if isinstance(node.slice, ast.Tuple) else [node.slice]
    name = (base.attr if isinstance(base, ast.Attribute) else getattr(base, "id", "")).lower()
    if name == "optional" and args:
        kind = _kind_from_annotation(args[0])
        return Kind(kind.name, kind.args, optional=True)
    if name in ("int", "float", "str", "bool"):
        return Kind(name)
    if name in ("list", "sequence", "iterable", "set", "frozenset", "collection"):
        return Kind("list", (_kind_from_annotation(args[0]),) if args else ())
    if name == "tuple":
        elems = [a for a in args if not (isinstance(a, ast.Constant) and a.value is Ellipsis)]
        return Kind("tuple", tuple(_kind_from_annotation(a) for a in elems))
    if name in ("dict", "mapping"):
        return Kind("dict", tuple(_kind_from_annotation(a) for a in args[:2]))
    return Kind("any")


def _kind_from_value(value) -> Kind:
    if isinstance(value, bool):
        return Kind("bool")
    if isinstance(value, (int, float, str)):
        return Kind(type(value).__name__)
    if isinstance(value, (list, set, frozenset)):
        first = next(iter(value), None)
        return Kind("list", (_kind_from_value(first),) if first is not None else ())
    if isinstance(value, tuple):
        return Kind("tuple", tuple(_kind_from_value(v) for v in value))
    if isinstance(value, dict):
        item = next(iter(value.items()), None)
        return Kind("dict", tuple(_kind_from_value(v) for v in item) if item else ())
    return Kind("any")


def _literals(tree: ast.Module) -> Literals:
    lits = Literals()
    docstrings = {id(n.body[0].value) for n in ast.walk(tree)
                  if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                  and n.body and isinstance(n.body[0], ast.Expr)}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or id(node) in docstrings:
            continue
        v = node.value
        if isinstance(v, bool) or v is None:
            continue
        if isinstance(v, int) and abs(v) <= 10**6 and v not in lits.ints:
            lits.ints.append(v)
        elif isinstance(v, float) and v not in lits.floats:
            lits.floats.append(v)
        elif isinstance(v, str) and 0 < len(v) <= 40 and v not in lits.strs:
            lits.strs.append(v)
    return lits


# ---------------------------------------------------------------- deger uretimi

def make_args(target: Target, strategy: str, rng: random.Random, lits: Literals,
              previous: tuple | None = None) -> tuple:
    """Hedef fonksiyon icin stratejiye gore bir arguman demeti uretir.

    ``previous``: "mutate" stratejisinin degistirecegi onceki girdi. Uygulanamayan
    stratejiler ("doctest" ornegi yok, "mutate" icin onceki girdi yok) "small"a duser.
    """
    if strategy == "doctest" and target.examples:
        return rng.choice(target.examples)
    if strategy == "mutate" and previous:
        return _mutate(previous, rng)
    if strategy in ("doctest", "mutate"):
        strategy = "small"
    values = []
    for p in target.params:
        s = rng.choice(_BASIC) if strategy == "mixed" else strategy
        values.append(make_value(target.resolved(p), s, rng, lits))
    return tuple(values)


def make_value(kind: Kind, strategy: str, rng: random.Random, lits: Literals, depth: int = 0):
    if kind.optional and strategy == "zero":
        return None
    name = kind.name
    if name == "any":
        name = "int"
    if name == "int":
        return _int(strategy, rng, lits)
    if name == "float":
        return _float(strategy, rng, lits)
    if name == "str":
        return _str(strategy, rng, lits)
    if name == "bool":
        return {"zero": False, "one": True}.get(strategy, rng.random() < 0.5)
    if name == "tuple":
        elems = kind.args or (Kind("int"), Kind("int"))
        return tuple(make_value(k, strategy, rng, lits, depth + 1) for k in elems)
    size = _size(strategy, rng, depth)
    if name == "dict":
        key, val = kind.args if len(kind.args) == 2 else (Kind("str"), Kind("int"))
        if key.name not in ("int", "float", "str", "bool"):     # anahtar hashlenebilir olmali
            key = Kind("str")
        inner = "small" if strategy in ("zero", "one") else strategy
        return {make_value(key, inner, rng, lits, depth + 1): make_value(val, inner, rng, lits, depth + 1)
                for _ in range(size)}
    # list
    inner = "small" if strategy in ("zero", "one", "large") else strategy
    items = [make_value(kind.elem, inner, rng, lits, depth + 1) for _ in range(size)]
    if strategy == "special" and items:
        # tekrarli ve sirali: siralama / tekillik kontrol eden dallar icin
        items = items + [rng.choice(items)]
        if rng.random() < 0.5:
            try:
                items.sort(reverse=rng.random() < 0.5)
            except TypeError:
                pass
    return items


def _size(strategy: str, rng: random.Random, depth: int) -> int:
    if strategy == "zero":
        return 0
    if strategy == "one":
        return 1
    if strategy == "large" and depth == 0:
        return rng.randint(8, 20)
    return rng.randint(2, 5)


def _int(strategy: str, rng: random.Random, lits: Literals) -> int:
    if strategy == "zero":
        return 0
    if strategy == "one":
        return 1
    if strategy == "negative":
        return -rng.randint(1, 10)
    if strategy == "large":
        return rng.choice((50, 100, 255, 997, 1000, rng.randint(11, 2000)))
    if strategy == "literal" and lits.ints:
        return rng.choice(lits.ints)
    if strategy == "boundary":
        return rng.choice(lits.ints or [0]) + rng.choice((-1, 1))
    if strategy == "special":
        return rng.choice((2, 3, 4, 7, 8, 9, 11, 13, 16, 25, 27, 64, 100, 121))
    return rng.randint(2, 10)


def _float(strategy: str, rng: random.Random, lits: Literals) -> float:
    pool = lits.floats + [float(i) for i in lits.ints]
    if strategy == "zero":
        return 0.0
    if strategy == "one":
        return 1.0
    if strategy == "negative":
        return -round(rng.uniform(0.1, 10), 2)
    if strategy == "large":
        return round(rng.uniform(100, 10_000), 1)
    if strategy == "literal" and pool:
        return rng.choice(pool)
    if strategy == "boundary":
        return round(rng.choice(pool or [0.0]) + rng.choice((-0.5, -0.01, 0.01, 0.5)), 4)
    if strategy == "special":
        return rng.randint(0, 10) + 0.5
    return round(rng.uniform(0.1, 10), 2)


def _str(strategy: str, rng: random.Random, lits: Literals) -> str:
    alphabet = lits.alphabet

    def word(lo: int, hi: int, chars: str = alphabet) -> str:
        return "".join(rng.choice(chars) for _ in range(rng.randint(lo, hi)))

    if strategy == "zero":
        return ""
    if strategy == "one":
        return rng.choice(alphabet)
    if strategy == "negative":
        # sayilardaki "negatif"in metindeki karsiligi: beklenmeyen karakter siniflari
        return word(3, 8, "abcXYZ019 _-.,!?")
    if strategy == "large":
        return word(15, 40)
    if strategy == "literal" and lits.strs:
        return "".join(rng.choice(lits.strs) for _ in range(rng.randint(1, 3)))
    if strategy == "boundary" and lits.strs:
        s = rng.choice(lits.strs)
        return s[:-1] if rng.random() < 0.5 else s + rng.choice(alphabet)
    if strategy == "special":
        half = word(1, 4)
        return rng.choice((half + half[::-1], half * 2, half[0] * rng.randint(2, 6), half + " " + half))
    return word(2, 6)


def _mutate(args: tuple, rng: random.Random) -> tuple:
    if not args:
        return args
    values = list(args)
    i = rng.randrange(len(values))
    values[i] = _mutate_value(values[i], rng)
    return tuple(values)


def _mutate_value(v, rng: random.Random):
    if isinstance(v, bool):
        return not v
    if isinstance(v, int):
        return rng.choice((v + 1, v - 1, v * 2, -v))
    if isinstance(v, float):
        return rng.choice((v + 1.0, v - 1.0, v / 2, -v))
    if isinstance(v, str):
        if not v:
            return "a"
        i = rng.randrange(len(v))
        return rng.choice((v[:i] + v[i + 1:], v[:i] + v[i] + v[i:], v[::-1], v.swapcase(), v + v))
    if isinstance(v, (list, tuple)):
        items = list(v)
        if not items:
            return type(v)([0])
        i = rng.randrange(len(items))
        op = rng.randrange(4)
        if op == 0:
            del items[i]
        elif op == 1:
            items.insert(i, items[i])
        elif op == 2:
            items[i] = _mutate_value(items[i], rng)
        else:
            items.reverse()
        return type(v)(items)
    if isinstance(v, dict):
        items = dict(v)
        if items:
            key = rng.choice(list(items))
            items[key] = _mutate_value(items[key], rng)
        return items
    return v
