"""Graphviz output: layers are horizontal bands, colour is the code category."""

from __future__ import annotations

from collections import Counter

from tools.callgraph.config import Config
from tools.callgraph.graph import Graph
from tools.callgraph.metrics import arrow_lengths

FILL = {"action": "#F3DCCB", "calculation": "#D8E6DA", "data": "#E9E8E2"}
STROKE = {"action": "#9C3D0E", "calculation": "#2B6338", "data": "#6B6B66"}
LONG, UPWARD, NORMAL = "#B42318", "#5B3FA6", "#77776F"
HEADER = (
    'rankdir=TB; nodesep=0.3; ranksep=0.55; fontname="PT Sans"; newrank=true; bgcolor="#FCFCFA";\n'
    'node [shape=box, style="filled,rounded", fontname="PT Sans", fontsize=26, color="#161616", fontcolor="#161616"];\n'
    'edge [arrowsize=0.8, fontname="PT Sans", fontsize=20];\n'
)


def functions_dot(graph: Graph, config: Config) -> str:
    lengths = arrow_lengths(graph, config)
    bands = _bands({config.layer_of(name) for name in graph.nodes})
    for name, node in graph.nodes.items():
        fill = FILL[config.category_of(name)]
        bands[config.layer_of(name)].append(
            f'"{name}" [label="{node.label}", fillcolor="{fill}", color="{STROKE[config.category_of(name)]}"];'
        )
    edges = [
        f'"{source}" -> "{target}" [color="{_color(lengths[source, target])}"];'
        for source, target in sorted(graph.edges)
    ]
    return _digraph(config, bands, edges)


def modules_dot(graph: Graph, config: Config) -> str:
    group_of = _groups(graph, config)
    members: dict[str, list[str]] = {}
    for name, group in group_of.items():
        members.setdefault(group, []).append(name)
    layer = {g: max(config.layer_of(n) for n in names) for g, names in members.items()}
    category = {
        g: Counter(config.category_of(n) for n in names).most_common(1)[0][0]
        for g, names in members.items()
    }
    bands = _bands(set(layer.values()))
    for group, number in sorted(layer.items()):
        fill, stroke = FILL[category[group]], STROKE[category[group]]
        bands[number].append(f'"{group}" [fillcolor="{fill}", color="{stroke}"];')
    weights = Counter(
        (group_of[source], group_of[target])
        for source, target in graph.edges
        if group_of[source] != group_of[target]
    )
    edges = [
        _module_edge(a, b, count, layer[a] - layer[b])
        for (a, b), count in sorted(weights.items())
    ]
    return _digraph(config, bands, edges)


def _module_edge(source: str, target: str, count: int, length: int) -> str:
    """Only short arrows carry their call count: on long ones it would sit mid-way between layers."""
    label = f'label="{count}", ' if length < 2 else ""
    return f'"{source}" -> "{target}" [{label}color="{_color(length)}"];'


def _groups(graph: Graph, config: Config) -> dict[str, str]:
    """Modules of one package on one layer are drawn as a single node."""
    modules = {
        (node.module, config.layer_of(name)) for name, node in graph.nodes.items()
    }
    size = Counter((module.split(".")[0], layer) for module, layer in modules)
    group_of = {}
    for name, node in graph.nodes.items():
        package = node.module.split(".")[0]
        crowded = size[package, config.layer_of(name)] > 1
        group_of[name] = package if crowded else node.module
    return group_of


def _bands(numbers: set[int]) -> dict[int, list[str]]:
    return {number: [] for number in sorted(numbers, reverse=True)}


def _color(length: int) -> str:
    return UPWARD if length < 0 else LONG if length >= 2 else NORMAL


def _digraph(config: Config, bands: dict[int, list[str]], edges: list[str]) -> str:
    lines = ["digraph calls {", HEADER]
    for number, nodes in bands.items():
        label = f"{number} · {config.layer_name(number)}"
        cell = f'<<TABLE BORDER="0" CELLBORDER="0"><TR><TD WIDTH="380" ALIGN="RIGHT">{label}</TD></TR></TABLE>>'
        lines.append(
            f'{{ rank=same; "L{number}" [shape=plaintext, style="", fontsize=24, label={cell}];'
        )
        lines += nodes + ["}"]
    ranks = [f'"L{number}"' for number in bands]
    lines.append(" -> ".join(ranks) + " [style=invis];")
    return "\n".join(lines + edges + ["}"]) + "\n"
