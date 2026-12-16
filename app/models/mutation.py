"""Mutation testi: kaynak modulun mutantlarini uretir ve testlerin kac tanesini
oldurdugunu olcer.

mutmut 3.x Windows'ta calismiyor (fork kullanir), cosmic-ray ise her calistirma
icin oturum veritabani ve yapilandirma dosyasi istiyor. RL'de adim basina
olcum yapilacagi icin mutmut'un temel operatorleri burada ``ast`` ile
uygulanir; mutantlar TestRunner'in gecici klasorunde ayri pytest surecinde
calistirilir.

Durumlar (mutmut ile ayni anlamda):
  killed       en az bir test kaldi
  timeout      zaman asimi; oldurulmus sayilir
  survived     testler gecti
  no_coverage  mutasyon testlerin hic calistirmadigi satirda; calistirilmadan
               survived sayilir
"""
from __future__ import annotations

import ast
import copy
import random
from dataclasses import dataclass, field

KILLED, TIMEOUT, SURVIVED, NO_COVERAGE = "killed", "timeout", "survived", "no_coverage"

# Ikili / karsilastirma / mantiksal operator degisimleri
_BINOP = {
    ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult,
    ast.FloorDiv: ast.Div, ast.Mod: ast.Div, ast.Pow: ast.Mult,
    ast.LShift: ast.RShift, ast.RShift: ast.LShift,
    ast.BitAnd: ast.BitOr, ast.BitOr: ast.BitAnd, ast.BitXor: ast.BitAnd,
}
_CMPOP = {
    ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.Is: ast.IsNot, ast.IsNot: ast.Is,
    ast.In: ast.NotIn, ast.NotIn: ast.In,
}
_BOOLOP = {ast.And: ast.Or, ast.Or: ast.And}
_SYMBOL = {
    ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/", ast.FloorDiv: "//", ast.Mod: "%",
    ast.Pow: "**", ast.LShift: "<<", ast.RShift: ">>", ast.BitAnd: "&", ast.BitOr: "|",
    ast.BitXor: "^", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">=", ast.Eq: "==",
    ast.NotEq: "!=", ast.Is: "is", ast.IsNot: "is not", ast.In: "in", ast.NotIn: "not in",
    ast.And: "and", ast.Or: "or",
}


@dataclass
class Mutant:
    id: int
    line: int
    operator: str                   # "binop", "compare", "boolop", "not", "number", ...
    original: str
    replacement: str
    status: str = ""                # KILLED, TIMEOUT, SURVIVED, NO_COVERAGE; calistirilmadiysa ""
    duration: float = 0.0

    @property
    def detected(self) -> bool:
        return self.status in (KILLED, TIMEOUT)


@dataclass
class MutationResult:
    mutants: list[Mutant] = field(default_factory=list)
    generated: int = 0              # uretilen mutant sayisi (max_mutants ile kesilmeden once)
    duration: float = 0.0
    message: str = ""

    def count(self, status: str) -> int:
        return sum(m.status == status for m in self.mutants)

    @property
    def total(self) -> int:
        return sum(bool(m.status) for m in self.mutants)

    @property
    def score(self) -> float | None:
        """0-100; olculecek mutant yoksa None."""
        return 100.0 * sum(m.detected for m in self.mutants) / self.total if self.total else None


# ------------------------------------------------------------------ uretim

def _is_docstring(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    parent = parents.get(node)
    if not isinstance(parent, ast.Expr):
        return False
    owner = parents.get(parent)
    return isinstance(owner, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) \
        and owner.body[0] is parent


def _points(tree: ast.Module) -> list[tuple[ast.AST, str, int | None]]:
    """Mutasyon noktalari: (dugum, operator, karsilastirmadaki indeks)."""
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    # Tip ipuclari ve dekoratorler degistirilmez
    skip: set[ast.AST] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            hints = [a.annotation for a in node.args.args + node.args.kwonlyargs if a.annotation]
            for sub in hints + [node.returns] + node.decorator_list:
                if sub is not None:
                    skip.update(ast.walk(sub))
        elif isinstance(node, ast.AnnAssign):
            skip.update(ast.walk(node.annotation))

    points: list[tuple[ast.AST, str, int | None]] = []
    for node in ast.walk(tree):
        if node in skip:
            continue
        if isinstance(node, (ast.BinOp, ast.AugAssign)) and type(node.op) in _BINOP:
            points.append((node, "binop", None))
        elif isinstance(node, ast.Compare):
            points += [(node, "compare", i) for i, op in enumerate(node.ops) if type(op) in _CMPOP]
        elif isinstance(node, ast.BoolOp):
            points.append((node, "boolop", None))
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            points.append((node, "not", None))
        elif isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                points.append((node, "bool", None))
            elif isinstance(node.value, (int, float)):
                points.append((node, "number", None))
            elif isinstance(node.value, str) and not _is_docstring(node, parents) \
                    and not isinstance(parents.get(node), ast.JoinedStr):
                points.append((node, "string", None))
        elif isinstance(node, ast.Return) and node.value is not None \
                and not (isinstance(node.value, ast.Constant) and node.value.value is None):
            points.append((node, "return", None))
        elif isinstance(node, (ast.Break, ast.Continue)):
            points.append((node, "loop", None))
    return points


def _apply(node: ast.AST, operator: str, index: int | None) -> tuple[str, str, ast.AST | None]:
    """Dugumu yerinde degistirir; (eski, yeni, yerine konacak dugum veya None) doner."""
    if operator == "binop":
        old = type(node.op)
        node.op = _BINOP[old]()
        return _SYMBOL[old], _SYMBOL[type(node.op)], None
    if operator == "compare":
        old = type(node.ops[index])
        node.ops[index] = _CMPOP[old]()
        return _SYMBOL[old], _SYMBOL[type(node.ops[index])], None
    if operator == "boolop":
        old = type(node.op)
        node.op = _BOOLOP[old]()
        return _SYMBOL[old], _SYMBOL[type(node.op)], None
    if operator == "not":
        return "not", "", node.operand
    if operator == "bool":
        old = node.value
        node.value = not old
        return repr(old), repr(node.value), None
    if operator == "number":
        old = node.value
        node.value = old + 1
        return repr(old), repr(node.value), None
    if operator == "string":
        old = node.value
        node.value = f"XX{old}XX"
        return repr(old), repr(node.value), None
    if operator == "return":
        old = ast.unparse(node.value)
        node.value = ast.Constant(None)
        return f"return {old}", "return None", None
    if operator == "loop":
        new: ast.AST = ast.Continue() if isinstance(node, ast.Break) else ast.Break()
        return ("break", "continue", new) if isinstance(node, ast.Break) else ("continue", "break", new)
    raise ValueError(operator)


class _Replace(ast.NodeTransformer):
    def __init__(self, target: ast.AST, new: ast.AST):
        self.target, self.new = target, new

    def visit(self, node: ast.AST) -> ast.AST:
        return self.new if node is self.target else self.generic_visit(node)


def generate_mutants(source: str) -> list[tuple[Mutant, str]]:
    """Kaynaktaki her mutasyon noktasi icin (Mutant, mutant kaynak kodu)."""
    tree = ast.parse(source)
    out = []
    for i, (_, operator, index) in enumerate(_points(tree)):
        # Her mutant icin agacin temiz bir kopyasi; noktalar ayni sirayla yeniden bulunur
        mtree = copy.deepcopy(tree)
        node, _, _ = _points(mtree)[i]
        old, new, replacement = _apply(node, operator, index)
        if replacement is not None:
            mtree = _Replace(node, ast.copy_location(replacement, node)).visit(mtree)
        ast.fix_missing_locations(mtree)
        out.append((Mutant(id=i, line=node.lineno, operator=operator, original=old, replacement=new),
                    ast.unparse(mtree)))
    return out


def select(mutants: list[tuple[Mutant, str]], limit: int | None, seed: int = 0) -> list[tuple[Mutant, str]]:
    """En fazla ``limit`` mutant; secim tekrarlanabilir, kaynak sirasi korunur."""
    if not limit or len(mutants) <= limit:
        return mutants
    # Tohumlu RNG bilerek: amac tekrarlanabilir ornekleme, guvenlik degil (Sonar S2245)
    keep = sorted(random.Random(seed).sample(range(len(mutants)), limit))  # NOSONAR
    return [mutants[i] for i in keep]
