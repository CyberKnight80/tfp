"""Call graph around chosen functions, down to the language and its standard tools.

python -m tools.callgraph.focus PACKAGE LAYERS FOCUS OUT_DIR

Language constructs are drawn for the targets and what they call: that is the
code under study, the callers above only give context.

FOCUS is a json file `{"targets": [...], "shallow": [...], "caller_depth": 2}`.
The callers of a target are drawn up to `caller_depth` calls away (up to the
entry points without it, only direct callers for a shallow target), together
with everything the targets call. The level of a node comes
from the graph itself: 0 for the language, otherwise one more than its highest
callee.
"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from html import escape
from pathlib import Path

from tools.callgraph.config import Config, load_config
from tools.callgraph.graph import Graph, Node, build_graph
from tools.callgraph.index import build_index
from tools.callgraph.language import LOOPS, constructs, tool_calls
from tools.callgraph.metrics import measure
from tools.callgraph.render import FILL, HEADER, NORMAL, STROKE

LANG, TOOL = "lang:", "tool:"
LANG_FILL, LANG_STROKE = "#F6DDD9", "#B42318"
TOOL_FILL, TOOL_STROKE = "#DCE6F5", "#2F5DA8"
LEGEND = (
    "красные: циклы, индексы, изменение на месте; синие: функциональные инструменты"
    "; толстая рамка: выбранные функции"
)


@dataclass(frozen=True)
class Focus:
    graph: Graph
    targets: frozenset[str]
    levels: dict[str, int]


def focus_graph(
    graph: Graph,
    bodies: dict[str, ast.FunctionDef],
    targets: list[str],
    shallow: set[str],
    caller_depth: int | None = None,
) -> Focus:
    missing = set(targets) - graph.nodes.keys()
    if missing:
        raise KeyError(f"not in the graph: {sorted(missing)}")
    callers, callees = _neighbours(graph, reverse=True), _neighbours(graph)
    below = set(targets)
    for target in targets:
        below |= _reach(target, callees)
    kept = set(below)
    for target in targets:
        kept |= _reach(target, callers, 1 if target in shallow else caller_depth)
    nodes = {name: graph.nodes[name] for name in kept}
    edges = {
        (source, target) for source, target in graph.edges if {source, target} <= kept
    }
    for name in below & bodies.keys():
        for label in constructs(bodies[name]):
            nodes[LANG + label] = Node(LANG + label, "", label)
            edges.add((name, LANG + label))
        for tool in tool_calls(bodies[name]):
            nodes[TOOL + tool] = Node(TOOL + tool, "", f"{tool}()")
            edges.add((name, TOOL + tool))
    focused = Graph(nodes, frozenset(edges), frozenset())
    return Focus(focused, frozenset(targets), _levels(focused))


def _levels(graph: Graph) -> dict[str, int]:
    """0 for the language, otherwise one more than the highest callee (so at least 1)."""
    callees = _neighbours(graph)
    levels: dict[str, int] = {}

    def level(name: str, path: frozenset[str]) -> int:
        if name not in levels:
            below = [level(t, path | {name}) for t in callees[name] if t not in path]
            levels[name] = 0 if _is_language(name) else 1 + max(below, default=0)
        return levels[name]

    for name in graph.nodes:
        level(name, frozenset())
    return levels


def package_metrics(bodies: dict[str, ast.FunctionDef]) -> dict:
    loops = set(LOOPS.values())
    looping = [name for name, body in bodies.items() if constructs(body) & loops]
    calls = Counter(tool for body in bodies.values() for tool in tool_calls(body))
    return {
        "functions": len(bodies),
        "functions_with_loops": len(looping),
        "tool_calls": dict(sorted(calls.items())),
    }


def focus_metrics(focus: Focus) -> dict:
    project = [name for name in focus.graph.nodes if not _is_language(name)]
    return {
        "nodes": len(project),
        "language_nodes": len(focus.graph.nodes) - len(project),
        "arrows": len(focus.graph.edges),
        "targets": {
            name: _target_summary(focus, name) for name in sorted(focus.targets)
        },
    }


def focus_dot(focus: Focus, config: Config) -> str:
    by_level: dict[int, list[str]] = {}
    for name in sorted(focus.graph.nodes):
        by_level.setdefault(focus.levels[name], []).append(name)
    order = sorted(by_level, reverse=True)
    lines = ["digraph focus {", HEADER]
    for level in order:
        lines.append(
            f'{{ rank=same; "L{level}" [shape=plaintext, style="", fontsize=24, '
            f'label="{_level_name(level)}"];'
        )
        lines += [_node(focus, config, name) for name in by_level[level]] + ["}"]
    if len(order) > 1:
        lines.append(" -> ".join(f'"L{level}"' for level in order) + " [style=invis];")
    lines += [_edge(source, target) for source, target in sorted(focus.graph.edges)]
    lines.append(f'label="{LEGEND}"; labelloc=b; fontsize=24;')
    return "\n".join(lines + ["}"]) + "\n"


def _target_summary(focus: Focus, name: str) -> dict:
    called = [target for source, target in focus.graph.edges if source == name]
    return {
        "level": focus.levels[name],
        "constructs": sorted(
            t.removeprefix(LANG) for t in called if t.startswith(LANG)
        ),
        "tools": sorted(t.removeprefix(TOOL) for t in called if t.startswith(TOOL)),
    }


def _neighbours(graph: Graph, reverse: bool = False) -> dict[str, set[str]]:
    found: dict[str, set[str]] = {name: set() for name in graph.nodes}
    for source, target in graph.edges:
        found[target if reverse else source].add(source if reverse else target)
    return found


def _reach(
    start: str, neighbours: dict[str, set[str]], depth: int | None = None
) -> set[str]:
    """Everything reachable from `start`, at most `depth` steps away if given."""
    seen, frontier, step = set(), {start}, 0
    while frontier and (depth is None or step < depth):
        frontier = {name for current in frontier for name in neighbours[current]} - seen
        seen |= frontier
        step += 1
    return seen


def _is_language(name: str) -> bool:
    return name.startswith((LANG, TOOL))


def _level_name(level: int) -> str:
    return "уровень 0\\nязык и stdlib" if level == 0 else f"уровень {level}"


def _node(focus: Focus, config: Config, name: str) -> str:
    node = focus.graph.nodes[name]
    if _is_language(name):
        fill, stroke = (
            (LANG_FILL, LANG_STROKE)
            if name.startswith(LANG)
            else (TOOL_FILL, TOOL_STROKE)
        )
        label = node.label.replace(" ", "\\n", 1)
        return f'"{name}" [label="{label}", style="filled", fillcolor="{fill}", color="{stroke}"];'
    category = config.category_of(name)
    width = ", penwidth=5" if name in focus.targets else ""
    return (
        f'"{name}" [label={_label(node)}, fillcolor="{FILL[category]}", '
        f'color="{STROKE[category]}"{width}];'
    )


def _label(node: Node) -> str:
    """Two lines, owner over name, so that a level of the graph stays narrow."""
    qualified = (
        node.label
        if "." in node.label
        else f"{node.module.split('.')[-1]}.{node.label}"
    )
    owner, _, name = qualified.rpartition(".")
    return f'<<FONT POINT-SIZE="19" COLOR="#5F5F5F">{escape(owner)}</FONT><BR/>{escape(name)}>'


def _edge(source: str, target: str) -> str:
    color = (
        LANG_STROKE
        if target.startswith(LANG)
        else TOOL_STROKE
        if target.startswith(TOOL)
        else NORMAL
    )
    return f'"{source}" -> "{target}" [color="{color}"];'


def main(package: str, layers_path: str, focus_path: str, out_dir: str) -> None:
    config = load_config(Path(layers_path))
    spec = json.loads(Path(focus_path).read_text())
    root = Path(package)
    graph = build_graph(root, config)
    bodies = {
        name: definition.node
        for name, definition in build_index(root).functions.items()
        if name in graph.nodes
    }
    focus = focus_graph(
        graph,
        bodies,
        spec["targets"],
        set(spec.get("shallow", [])),
        spec.get("caller_depth"),
    )
    out = Path(out_dir)
    dot = out / "focus.dot"
    dot.write_text(focus_dot(focus, config))
    subprocess.run(["dot", "-Tsvg", dot, "-o", dot.with_suffix(".svg")], check=True)
    metrics = {
        "package": package_metrics(bodies),
        "focus": focus_metrics(focus),
        "layers": measure(graph, config),
    }
    text = json.dumps(metrics, indent=2, ensure_ascii=False) + "\n"
    (out / "metrics.json").write_text(text)
    sys.stdout.write(text)


if __name__ == "__main__":
    main(*sys.argv[1:])
