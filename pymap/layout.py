"""Place file nodes so that no two node+label boxes overlap when the page opens."""

from __future__ import annotations

import networkx as nx

CHAR_W = 6.6  # px per character of an 11px label (rough, Latin file names)
NODE_H = 64  # circle + label below it


def box_size(label: str) -> tuple[float, float]:
    return max(48.0, len(label) * CHAR_W + 16), NODE_H


def compute_positions(nodes: dict[str, str], edges: list[tuple[str, str]], seed: int = 7) -> dict[str, tuple[float, float]]:
    """nodes: id -> label. Returns id -> (x, y) in pixels, deterministic for the same input."""
    if not nodes:
        return {}
    g = nx.Graph()
    g.add_nodes_from(sorted(nodes))
    g.add_edges_from(edges)
    lonely = sorted(v for v in g.nodes if g.degree(v) == 0)
    g.remove_nodes_from(lonely)
    placed = _place_connected(g, nodes, seed) if g.number_of_nodes() else {}
    # files with no project import either way go in a row under the graph, not far off at random
    if lonely:
        ys = [p[1] for p in placed.values()] or [0.0]
        xs = [p[0] for p in placed.values()] or [0.0]
        y = max(ys) + 110
        widths = [box_size(nodes[v])[0] + 24 for v in lonely]
        x = (min(xs) + max(xs)) / 2 - sum(widths) / 2
        for v, w in zip(lonely, widths):
            placed[v] = (round(x + w / 2, 1), round(y, 1))
            x += w
    return placed


def _place_connected(g: nx.Graph, nodes: dict[str, str], seed: int) -> dict[str, tuple[float, float]]:
    n = g.number_of_nodes()
    pos = nx.kamada_kawai_layout(g) if nx.is_connected(g) and n > 2 else nx.spring_layout(g, seed=seed)
    pos = nx.spring_layout(g, pos=pos, seed=seed, k=1.6 / max(n, 1) ** 0.5, iterations=60)
    xs = [p[0] for p in pos.values()]
    ys = [p[1] for p in pos.values()]
    span_x = (max(xs) - min(xs)) or 1
    span_y = (max(ys) - min(ys)) or 1
    # fill a landscape box (the graph area is wider than tall)
    width = 150 * n ** 0.5 + 200
    height = width * 0.62
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    pts = {k: [(float(v[0]) - cx) / span_x * width, (float(v[1]) - cy) / span_y * height] for k, v in pos.items()}
    return remove_overlaps(pts, {k: box_size(nodes[k]) for k in pts})


def remove_overlaps(pts: dict[str, list[float]], sizes: dict[str, tuple[float, float]],
                    gap: float = 10, max_rounds: int = 800) -> dict[str, tuple[float, float]]:
    ids = sorted(pts)
    for _ in range(max_rounds):
        moved = False
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                (ax, ay), (bx, by) = pts[a], pts[b]
                (aw, ah), (bw, bh) = sizes[a], sizes[b]
                ox = (aw + bw) / 2 + gap - abs(ax - bx)
                oy = (ah + bh) / 2 + gap - abs(ay - by)
                if ox > 0 and oy > 0:
                    moved = True
                    # push apart along the line between the centres, by the smaller overlap,
                    # so crowded spots spread out in every direction instead of into a column
                    dx, dy = ax - bx, ay - by
                    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
                        dx = 1.0
                    norm = (dx * dx + dy * dy) ** 0.5
                    d = min(ox, oy) / 2 + 1
                    ux, uy = dx / norm, dy / norm
                    pts[a][0] += ux * d
                    pts[a][1] += uy * d
                    pts[b][0] -= ux * d
                    pts[b][1] -= uy * d
        if not moved:
            break
    return {k: (round(v[0], 1), round(v[1], 1)) for k, v in pts.items()}


def overlaps(pos: dict[str, tuple[float, float]], labels: dict[str, str]) -> list[tuple[str, str]]:
    """Pairs whose node+label boxes overlap (used by tests)."""
    out = []
    ids = sorted(pos)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            (aw, ah), (bw, bh) = box_size(labels[a]), box_size(labels[b])
            if abs(pos[a][0] - pos[b][0]) < (aw + bw) / 2 and abs(pos[a][1] - pos[b][1]) < (ah + bh) / 2:
                out.append((a, b))
    return out
