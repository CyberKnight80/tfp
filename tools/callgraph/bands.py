"""Layered call graph as one svg: a shaded band per layer, a box per function, curves for calls."""

from __future__ import annotations

from html import escape

from tools.callgraph.config import Config
from tools.callgraph.graph import Graph
from tools.callgraph.metrics import arrow_lengths
from tools.callgraph.render import FILL, LONG, NORMAL, STROKE

WIDTH, LABEL_W, MARGIN = 2400, 330, 24
MIN_BAND = 104
NODE_H, ROW_GAP, BAND_PAD, BAND_GAP, CHAR_W = 26, 12, 20, 8, 7.4
LEGEND_H = 64
BAND_FILL = ("#F1F0EB", "#F6F5F1")
MID = "#D98A1F"
FAINT = "#B7B6AE"
FONT = "'PT Sans', Arial, sans-serif"
EDGE_STYLES = {
    "near": (NORMAL, 0.9, 0.35, ""),
    "data": (FAINT, 0.9, 0.55, ' stroke-dasharray="4 3"'),
    "skip1": (MID, 1.3, 0.85, ""),
    "skip2": (LONG, 1.6, 0.95, ""),
}


def bands_svg(graph: Graph, config: Config) -> str:
    layout = _layout(graph, config)
    lengths = arrow_lengths(graph, config)
    height = layout["height"]
    parts = [
        f'<svg width="{WIDTH}" height="{height}" xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {WIDTH} {height}" font-family="{FONT}">',
        _defs(),
        f'<rect width="{WIDTH}" height="{height}" fill="#FCFCFA"/>',
        _legend(),
    ]
    parts += [
        _band(config, number, top, bottom, i)
        for i, (number, top, bottom) in enumerate(layout["bands"])
    ]
    parts += _edges(graph, config, layout["boxes"], lengths)
    parts += [_box(graph, config, name, box) for name, box in layout["boxes"].items()]
    return "\n".join(parts + ["</svg>"]) + "\n"


def _layout(graph: Graph, config: Config) -> dict:
    by_layer: dict[int, list[str]] = {}
    for name in sorted(graph.nodes, key=lambda n: (graph.nodes[n].module, n)):
        by_layer.setdefault(config.layer_of(name), []).append(name)
    boxes: dict[str, tuple[float, float, float]] = {}
    bands, top = [], LEGEND_H
    for number in sorted(by_layer, reverse=True):
        rows = _rows(graph, by_layer[number])
        bottom = top + max(
            MIN_BAND, len(rows) * (NODE_H + ROW_GAP) - ROW_GAP + 2 * BAND_PAD
        )
        for row_index, row in enumerate(rows):
            used = sum(width for _, width in row) + 12 * (len(row) - 1)
            x = LABEL_W + (WIDTH - LABEL_W - MARGIN - used) / 2
            y = top + BAND_PAD + row_index * (NODE_H + ROW_GAP)
            for name, width in row:
                boxes[name] = (x, y, width)
                x += width + 12
        bands.append((number, top, bottom))
        top = bottom + BAND_GAP
    return {"boxes": boxes, "bands": bands, "height": top + MARGIN // 2}


def _rows(graph: Graph, names: list[str]) -> list[list[tuple[str, float]]]:
    limit = WIDTH - LABEL_W - 2 * MARGIN
    rows: list[list[tuple[str, float]]] = [[]]
    used = 0.0
    for name in names:
        width = len(graph.nodes[name].label) * CHAR_W + 16
        if rows[-1] and used + width > limit:
            rows.append([])
            used = 0.0
        rows[-1].append((name, width))
        used += width + 12
    return rows


def _defs() -> str:
    markers = "".join(
        f'<marker id="a-{kind}" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" '
        f'orient="auto-start-reverse"><path d="M0,0 L8,4 L0,8 z" fill="{style[0]}"/></marker>'
        for kind, style in EDGE_STYLES.items()
    )
    return f"<defs>{markers}</defs>"


def _legend() -> str:
    items, x = [], MARGIN
    for category, text in (
        ("action", "действие"),
        ("calculation", "вычисление"),
        ("data", "данные"),
    ):
        items.append(
            f'<rect x="{x}" y="22" width="22" height="18" rx="4" fill="{FILL[category]}" stroke="{STROKE[category]}"/>'
            f'<text x="{x + 30}" y="37" font-size="18" fill="#2A2A28">{text}</text>'
        )
        x += 150
    for kind, text in (
        ("near", "тот же или соседний слой"),
        ("skip1", "через 1 слой"),
        ("skip2", "через 2 слоя и больше"),
        ("data", "к данным, не длиннее 1"),
    ):
        color, width, _, dash = EDGE_STYLES[kind]
        items.append(
            f'<line x1="{x}" y1="31" x2="{x + 44}" y2="31" stroke="{color}" stroke-width="{width + 0.6}"{dash}/>'
            f'<text x="{x + 54}" y="37" font-size="18" fill="#2A2A28">{text}</text>'
        )
        x += 54 + len(text) * 9.6 + 34
    return "".join(items)


def _band(config: Config, number: int, top: float, bottom: float, index: int) -> str:
    title = escape(f"{number}. {config.layer_name(number)}")
    lines = _wrap(config.layer_description(number), 36)
    text = "".join(
        f'<text x="{MARGIN}" y="{top + 62 + 18 * i}" font-size="15" fill="#5E5E59">{escape(line)}</text>'
        for i, line in enumerate(lines)
    )
    return (
        f'<rect x="{MARGIN // 2}" y="{top}" width="{WIDTH - MARGIN}" height="{bottom - top}" rx="6" '
        f'fill="{BAND_FILL[index % 2]}" stroke="#E1E0DA"/>'
        f'<text x="{MARGIN}" y="{top + 34}" font-size="21" font-weight="700" fill="#161616">{title}</text>{text}'
    )


def _wrap(text: str, width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return [*lines, line] if line else lines


def _edges(graph: Graph, config: Config, boxes: dict, lengths: dict) -> list[str]:
    def kind(edge: tuple[str, str]) -> str:
        length = lengths[edge]
        if length >= 3:
            return "skip2"
        if length == 2:
            return "skip1"
        return "data" if config.category_of(edge[1]) == "data" else "near"

    order = {"data": 0, "near": 1, "skip1": 2, "skip2": 3}
    paths = []
    for edge in sorted(graph.edges, key=lambda e: (order[kind(e)], e)):
        style = kind(edge)
        color, width, opacity, dash = EDGE_STYLES[style]
        marker = f' marker-end="url(#a-{style})"' if style in ("skip1", "skip2") else ""
        paths.append(
            f'<path d="{_curve(boxes[edge[0]], boxes[edge[1]])}" fill="none" stroke="{color}" '
            f'stroke-width="{width}" opacity="{opacity}"{dash}{marker}/>'
        )
    return paths


def _curve(source: tuple, target: tuple) -> str:
    sx, sy, sw = source
    tx, ty, tw = target
    x1, x2 = sx + sw / 2, tx + tw / 2
    if ty > sy:
        y1, y2, bend = sy + NODE_H, ty, max(30.0, (ty - sy) * 0.4)
        return f"M{x1:.0f},{y1:.0f} C{x1:.0f},{y1 + bend:.0f} {x2:.0f},{y2 - bend:.0f} {x2:.0f},{y2:.0f}"
    return f"M{x1:.0f},{sy:.0f} C{x1:.0f},{sy - 34:.0f} {x2:.0f},{ty - 34:.0f} {x2:.0f},{ty:.0f}"


def _box(graph: Graph, config: Config, name: str, box: tuple) -> str:
    x, y, width = box
    category = config.category_of(name)
    return (
        f'<rect x="{x:.0f}" y="{y:.0f}" width="{width:.0f}" height="{NODE_H}" rx="6" '
        f'fill="{FILL[category]}" stroke="{STROKE[category]}"/>'
        f'<text x="{x + width / 2:.0f}" y="{y + 18:.0f}" font-size="14" text-anchor="middle" fill="#161616">'
        f"{escape(graph.nodes[name].label)}</text>"
    )
