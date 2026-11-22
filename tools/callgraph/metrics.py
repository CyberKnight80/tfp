"""Layer metrics of a call graph: how far do arrows reach."""

from __future__ import annotations

from collections import Counter

from tools.callgraph.config import Config
from tools.callgraph.graph import Graph

LOWEST_LAYERS = 2


def arrow_lengths(graph: Graph, config: Config) -> dict[tuple[str, str], int]:
    return {
        (source, target): config.layer_of(source) - config.layer_of(target)
        for source, target in graph.edges
    }


def computed_levels(graph: Graph) -> dict[str, int]:
    """Height of each function: 0 for a leaf, else one more than its tallest callee."""
    callees: dict[str, list[str]] = {name: [] for name in graph.nodes}
    for source, target in graph.edges:
        callees[source].append(target)
    levels: dict[str, int] = {}

    def height(name: str, path: frozenset[str]) -> int:
        if name not in levels:
            below = [height(t, path | {name}) for t in callees[name] if t not in path]
            levels[name] = 1 + max(below) if below else 0
        return levels[name]

    for name in graph.nodes:
        height(name, frozenset())
    return levels


def measure_computed(graph: Graph) -> dict:
    levels = computed_levels(graph)
    lengths = [levels[source] - levels[target] for source, target in graph.edges]
    long_sources = {s for (s, t) in graph.edges if levels[s] - levels[t] >= 2}
    return {
        "layers": max(levels.values()) + 1,
        "max_arrow": max(lengths),
        "long_arrows": sum(length >= 2 for length in lengths),
        "functions_with_long_arrows": len(long_sources),
    }


def measure(graph: Graph, config: Config) -> dict:
    lengths = arrow_lengths(graph, config)
    long_arrows = [edge for edge, length in lengths.items() if length >= 2]
    bottom = [edge for edge in long_arrows if config.layer_of(edge[1]) <= LOWEST_LAYERS]
    return {
        "layers": len({config.layer_of(name) for name in graph.nodes}),
        "nodes": len(graph.nodes),
        "arrows": len(lengths),
        "max_arrow": max(lengths.values()),
        "arrows_by_length": dict(sorted(Counter(lengths.values()).items())),
        "long_arrows": len(long_arrows),
        "functions_with_long_arrows": len({source for source, _ in long_arrows}),
        "functions_calling_bottom_directly": len({source for source, _ in bottom}),
        "upward_arrows": sum(length < 0 for length in lengths.values()),
        "computed": measure_computed(graph),
    }
