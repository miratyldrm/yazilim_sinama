"""US1: Python kaynak kodundan çağrı grafiği çıkarımı (ast + networkx)."""
from __future__ import annotations

import ast
from dataclasses import dataclass, field

import networkx as nx


@dataclass
class FunctionInfo:
    name: str          # nitelikli ad: "func" veya "Class.method"
    lineno: int
    calls: set[str] = field(default_factory=set)  # ham çağrı adları


class _DefCollector(ast.NodeVisitor):
    """Modüldeki tüm fonksiyon ve metot tanımlarını, içlerindeki çağrılarla toplar."""

    def __init__(self) -> None:
        self.functions: dict[str, FunctionInfo] = {}
        self._class_stack: list[str] = []
        self._func_stack: list[FunctionInfo] = []

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self._class_stack.append(node.name)
        self.generic_visit(node)
        self._class_stack.pop()

    def _visit_func(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        prefix = ".".join(self._class_stack)
        qualname = f"{prefix}.{node.name}" if prefix else node.name
        info = FunctionInfo(qualname, node.lineno)
        self.functions[qualname] = info
        self._func_stack.append(info)
        self.generic_visit(node)
        self._func_stack.pop()

    visit_FunctionDef = _visit_func
    visit_AsyncFunctionDef = _visit_func

    def visit_Call(self, node: ast.Call) -> None:
        if self._func_stack:
            name = _call_name(node.func)
            if name:
                self._func_stack[-1].calls.add(name)
        self.generic_visit(node)


def _call_name(func: ast.expr) -> str | None:
    """`foo()` -> "foo", `self.bar()` -> "self.bar", `a.b.c()` -> "a.b.c"."""
    parts: list[str] = []
    while isinstance(func, ast.Attribute):
        parts.append(func.attr)
        func = func.value
    if isinstance(func, ast.Name):
        parts.append(func.id)
        return ".".join(reversed(parts))
    return None


def _resolve(raw: str, caller: str, defined: dict[str, FunctionInfo]) -> str | None:
    """Ham çağrı adını modülde tanımlı bir fonksiyona eşler; bulunamazsa None."""
    if raw in defined:
        return raw
    head, _, attr = raw.partition(".")
    # self.method() / cls.method() -> çağıran ile aynı sınıftaki metot
    if head in ("self", "cls") and attr and "." in caller:
        candidate = f"{caller.rsplit('.', 1)[0]}.{attr}"
        if candidate in defined:
            return candidate
    # Sınıf örneği oluşturma: Foo() -> Foo.__init__
    init = f"{raw}.__init__"
    if init in defined:
        return init
    return None


def build_call_graph(source: str, include_external: bool = False) -> nx.DiGraph:
    """Kaynak koddan yönlü çağrı grafiği üretir.

    Düğümler fonksiyon adlarıdır; `external=True` olan düğümler modül dışı
    çağrılardır (yalnızca include_external=True ise eklenir).
    """
    tree = ast.parse(source)
    collector = _DefCollector()
    collector.visit(tree)
    defined = collector.functions

    graph = nx.DiGraph()
    for name, info in defined.items():
        graph.add_node(name, lineno=info.lineno, external=False)

    for name, info in defined.items():
        for raw in info.calls:
            target = _resolve(raw, name, defined)
            if target is not None:
                graph.add_edge(name, target)
            elif include_external:
                graph.add_node(raw, external=True)
                graph.add_edge(name, raw)
    return graph


def graph_summary(graph: nx.DiGraph) -> dict[str, int]:
    internal = [n for n, d in graph.nodes(data=True) if not d.get("external")]
    return {
        "fonksiyon_sayisi": len(internal),
        "cagri_sayisi": graph.number_of_edges(),
        "ozyinelemeli": sum(1 for n in internal if graph.has_edge(n, n)),
        "kok_fonksiyon": sum(1 for n in internal if graph.in_degree(n) == 0),
    }
