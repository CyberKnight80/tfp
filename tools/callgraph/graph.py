"""The call graph itself: nodes are functions and bare classes."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from tools.callgraph.config import Config
from tools.callgraph.index import build_index
from tools.callgraph.resolve import Resolver


@dataclass(frozen=True)
class Node:
    qualname: str
    module: str
    label: str


@dataclass(frozen=True)
class Graph:
    nodes: dict[str, Node]
    edges: frozenset[tuple[str, str]]
    unresolved: frozenset[tuple[str, str]]


def build_graph(root: Path, config: Config) -> Graph:
    index = build_index(root)
    resolver = Resolver(index)
    nodes = {}
    for definition in index.functions.values():
        nodes[definition.qualname] = Node(
            definition.qualname, definition.module, _label(definition)
        )
    for info in index.classes.values():
        if info.qualname not in map(_class_of_init, nodes):
            nodes[info.qualname] = Node(
                info.qualname,
                info.module,
                info.qualname.removeprefix(info.module + "."),
            )
    nodes = {name: node for name, node in nodes.items() if not config.is_ignored(name)}
    edges = frozenset(
        (source, target)
        for source in nodes
        for target in resolver.edges(source)
        if target in nodes and target != source
    )
    return Graph(nodes, edges, frozenset(resolver.unresolved))


def _label(definition) -> str:
    name = definition.qualname.removeprefix(definition.module + ".")
    return name.replace(".__init__", "()")


def _class_of_init(qualname: str) -> str:
    return qualname.removesuffix(".__init__")
