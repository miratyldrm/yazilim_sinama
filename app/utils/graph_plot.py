"""US1: Çağrı grafiğinin matplotlib ile çizimi."""
from __future__ import annotations

from collections import deque

import networkx as nx
from matplotlib.axes import Axes

INTERNAL_COLOR = "#4a90d9"
RECURSIVE_COLOR = "#e4572e"
EXTERNAL_COLOR = "#b0b0b0"
NODE_SIZE = 900


def _depths(graph: nx.DiGraph) -> dict[str, int]:
    """Her düğümün kök fonksiyonlara (kimsenin çağırmadığı) BFS uzaklığı."""
    depth: dict[str, int] = {}
    roots = [n for n in graph if all(p == n for p in graph.predecessors(n))]
    # Kökten ulaşılamayan döngüler (a <-> b) için kalan düğümlerden yeni BFS başlatılır.
    for start in roots + list(graph):
        if start in depth:
            continue
        depth[start] = 0
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for succ in graph.successors(node):
                if succ not in depth:
                    depth[succ] = depth[node] + 1
                    queue.append(succ)
    return depth


def _layout(graph: nx.DiGraph, depth: dict[str, int]) -> dict:
    """Katmanlı yerleşim: kökler en üstte, çağrılanlar bir alt satırda."""
    layered = graph.copy()
    nx.set_node_attributes(layered, depth, "layer")
    pos = nx.multipartite_layout(layered, subset_key="layer", align="horizontal")
    return {n: (x, -y) for n, (x, y) in pos.items()}


def draw_call_graph(graph: nx.DiGraph, ax: Axes) -> None:
    """Grafiği verilen eksene çizer.

    Modül içi fonksiyonlar mavi, özyinelemeli olanlar kırmızı daire;
    harici çağrılar gri kare ve kesikli kenarla gösterilir.
    """
    ax.clear()
    ax.set_axis_off()
    if graph.number_of_nodes() == 0:
        ax.text(0.5, 0.5, "Fonksiyon bulunamadı", ha="center", va="center", transform=ax.transAxes)
        return

    depth = _depths(graph)
    pos = _layout(graph, depth)
    external = {n for n, d in graph.nodes(data=True) if d.get("external")}
    internal = [n for n in graph if n not in external]
    colors = [RECURSIVE_COLOR if graph.has_edge(n, n) else INTERNAL_COLOR for n in internal]

    nx.draw_networkx_nodes(graph, pos, nodelist=internal, node_color=colors, node_size=NODE_SIZE, ax=ax)
    if external:
        nx.draw_networkx_nodes(graph, pos, nodelist=list(external), node_color=EXTERNAL_COLOR,
                               node_shape="s", node_size=NODE_SIZE, ax=ax)

    def draw_edges(edges: list[tuple[str, str]], **style) -> None:
        # Aynı satıra veya yukarı giden oklar düz çizilirse aradaki düğümlerin üstünden geçer; eğri çizilir.
        curved = [(u, v) for u, v in edges if u != v and depth[v] <= depth[u]]
        straight = [e for e in edges if e not in curved]
        for group, connection in ((straight, "arc3"), (curved, "arc3,rad=0.3")):
            if group:
                nx.draw_networkx_edges(graph, pos, edgelist=group, arrows=True, node_size=NODE_SIZE,
                                       connectionstyle=connection, ax=ax, **style)

    draw_edges([(u, v) for u, v in graph.edges if v not in external], arrowsize=15)
    draw_edges([(u, v) for u, v in graph.edges if v in external], arrowsize=12,
               style="dashed", edge_color=EXTERNAL_COLOR)

    nx.draw_networkx_labels(graph, pos, font_size=8, ax=ax,
                            bbox={"boxstyle": "round,pad=0.2", "fc": "white", "ec": "none", "alpha": 0.8})
    ax.margins(0.15)
