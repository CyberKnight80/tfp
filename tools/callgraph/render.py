"""Graphviz output: layers are horizontal bands, colour is the code category."""

from __future__ import annotations

from collections import Counter

from tools.callgraph.config import Config
from tools.callgraph.graph import Graph
from tools.callgraph.metrics import arrow_lengths

FILL = {"action": "#f8c9c4", "calculation": "#c6e3f7", "data": "#fbefb4"}
LONG, UPWARD, NORMAL = "#d62728", "#7b2cbf", "#8a8f98"
HEADER = (
    'rankdir=TB; nodesep=0.12; ranksep=0.7; fontname="Helvetica"; newrank=true;\n'
    'node [shape=box, style="filled,rounded", fontname="Helvetica", fontsize=10];\n'
    "edge [arrowsize=0.6];\n"
)


def functions_dot(graph: Graph, config: Config) -> str:
    lengths = arrow_lengths(graph, config)
    bands = _bands({config.layer_of(name) for name in graph.nodes})
    for name, node in graph.nodes.items():
        fill = FILL[config.category_of(name)]
        bands[config.layer_of(name)].append(
            f'"{name}" [label="{node.label}", fillcolor="{fill}"];'
        )
    edges = [
        f'"{source}" -> "{target}" [color="{_color(lengths[source, target])}"];'
        for source, target in sorted(graph.edges)
    ]
    return _digraph(config, bands, edges)


def modules_dot(graph: Graph, config: Config) -> str:
    module_of = {name: node.module for name, node in graph.nodes.items()}
    layer = {module: config.layer_of(name) for name, module in module_of.items()}
    layer = {
        module: max(config.layer_of(n) for n, m in module_of.items() if m == module)
        for module in layer
    }
    category = {
        module: Counter(
            config.category_of(n) for n, m in module_of.items() if m == module
        ).most_common(1)[0][0]
        for module in layer
    }
    bands = _bands(set(layer.values()))
    for module, number in sorted(layer.items()):
        bands[number].append(f'"{module}" [fillcolor="{FILL[category[module]]}"];')
    weights = Counter(
        (module_of[source], module_of[target])
        for source, target in graph.edges
        if module_of[source] != module_of[target]
    )
    edges = [
        f'"{a}" -> "{b}" [label="{count}", fontsize=9, color="{_color(layer[a] - layer[b])}"];'
        for (a, b), count in sorted(weights.items())
    ]
    return _digraph(config, bands, edges)


def _bands(numbers: set[int]) -> dict[int, list[str]]:
    return {number: [] for number in sorted(numbers, reverse=True)}


def _color(length: int) -> str:
    return UPWARD if length < 0 else LONG if length >= 2 else NORMAL


def _digraph(config: Config, bands: dict[int, list[str]], edges: list[str]) -> str:
    lines = ["digraph calls {", HEADER]
    for number, nodes in bands.items():
        label = f"{number} · {config.layer_name(number)}"
        lines.append(
            f'{{ rank=same; "L{number}" [shape=plaintext, style="", fontsize=12, label="{label}"];'
        )
        lines += nodes + ["}"]
    ranks = [f'"L{number}"' for number in bands]
    lines.append(" -> ".join(ranks) + " [style=invis];")
    return "\n".join(lines + edges + ["}"]) + "\n"
