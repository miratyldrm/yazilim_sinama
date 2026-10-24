from matplotlib.figure import Figure
from matplotlib.patches import FancyArrowPatch

from app.models.call_graph import build_call_graph
from app.utils.graph_plot import RECURSIVE_COLOR, draw_call_graph


def _draw(source, include_external=False):
    graph = build_call_graph(source, include_external=include_external)
    ax = Figure().add_subplot()
    draw_call_graph(graph, ax)
    return graph, ax


def test_every_node_and_edge_is_drawn(sample_path):
    graph, ax = _draw(sample_path.read_text(encoding="utf-8"))
    assert {t.get_text() for t in ax.texts} == set(graph.nodes)
    arrows = [p for p in ax.patches if isinstance(p, FancyArrowPatch)]
    assert len(arrows) == graph.number_of_edges()


def test_recursive_node_is_highlighted(sample_path):
    graph, ax = _draw(sample_path.read_text(encoding="utf-8"))
    nodes = ax.collections[0]
    internal = [n for n, d in graph.nodes(data=True) if not d["external"]]
    fib_color = nodes.get_facecolors()[internal.index("fib")]
    assert tuple(round(c, 2) for c in fib_color[:3]) == tuple(round(int(RECURSIVE_COLOR[i:i + 2], 16) / 255, 2) for i in (1, 3, 5))


def test_external_nodes_drawn_separately(sample_path):
    graph, ax = _draw(sample_path.read_text(encoding="utf-8"), include_external=True)
    assert "print" in graph
    assert len(ax.collections) == 2  # iç düğümler + harici düğümler


def test_empty_source():
    _, ax = _draw("x = 1\n")
    assert ax.texts[0].get_text() == "Fonksiyon bulunamadı"
