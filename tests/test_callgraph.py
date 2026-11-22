"""The call graph tool, checked on a tiny package written to a temp dir."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
import tempfile
import textwrap
import unittest
from pathlib import Path

from tools.callgraph.bands import bands_svg
from tools.callgraph.config import load_config
from tools.callgraph.graph import build_graph
from tools.callgraph.metrics import computed_levels, leaf_rule_levels, measure, measure_leaf_rule

PACKAGE = {
    "data.py": """
        from dataclasses import dataclass

        @dataclass(frozen=True)
        class Item:
            name: str
    """,
    "calc.py": """
        from pkg.data import Item

        def rename(item: Item, name: str) -> Item:
            return Item(name)
    """,
    "store.py": """
        from pkg import calc
        from pkg.data import Item

        class Store:
            def __init__(self, items: dict) -> None:
                self.items = items

            def save(self, item: Item) -> Item:
                self.items[item.name] = item
                return item

        class Shop:
            def __init__(self, store: Store) -> None:
                self.store = store

            def rename(self, item: Item) -> Item:
                return self.store.save(calc.rename(item, "x"))
    """,
}
CONFIG = {
    "ignore": [],
    "layers": [
        {"name": "top", "prefixes": ["store.Shop"]},
        {"name": "middle", "prefixes": ["store.Store"]},
        {"name": "calc", "prefixes": ["calc"]},
        {"name": "data", "prefixes": ["data"]},
    ],
    "categories": {"action": ["store"], "calculation": ["calc"], "data": ["data"]},
}


class CallGraphTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name) / "pkg"
        root.mkdir()
        for name, source in PACKAGE.items():
            (root / name).write_text(textwrap.dedent(source))
        (root / "__init__.py").write_text("")
        config_path = Path(tmp.name) / "layers.json"
        config_path.write_text(json.dumps(CONFIG))
        self.config = load_config(config_path)
        self.graph = build_graph(root, self.config)

    def test_method_calls_are_resolved_through_typed_attributes(self) -> None:
        self.assertIn(("store.Shop.rename", "store.Store.save"), self.graph.edges)

    def test_module_attribute_calls_are_resolved(self) -> None:
        self.assertIn(("store.Shop.rename", "calc.rename"), self.graph.edges)

    def test_class_without_init_is_a_node_and_instantiation_an_edge(self) -> None:
        self.assertIn(("calc.rename", "data.Item"), self.graph.edges)

    def test_class_with_init_is_represented_by_its_init(self) -> None:
        self.assertIn("store.Store.__init__", self.graph.nodes)
        self.assertNotIn("store.Store", self.graph.nodes)

    def test_metrics_count_long_arrows(self) -> None:
        metrics = measure(self.graph, self.config)
        self.assertEqual(metrics["layers"], 4)
        self.assertEqual(metrics["max_arrow"], 2)
        self.assertEqual(metrics["long_arrows"], 1)

    def test_computed_levels_grow_towards_the_caller(self) -> None:
        levels = computed_levels(self.graph)
        self.assertEqual(levels["data.Item"], 0)
        self.assertEqual(levels["store.Shop.rename"], 2)

    def test_bands_svg_is_valid_and_draws_every_function_and_layer(self) -> None:
        root = ET.fromstring(bands_svg(self.graph, self.config))
        texts = {element.text for element in root.iter("{http://www.w3.org/2000/svg}text")}
        self.assertTrue({node.label for node in self.graph.nodes.values()} <= texts)
        self.assertLessEqual({"4. top", "1. data"}, texts)

    def test_leaf_rule_puts_a_function_without_calls_right_under_its_caller(self) -> None:
        levels = leaf_rule_levels(self.graph)
        self.assertEqual(levels["store.Store.save"], levels["store.Shop.rename"] - 1)
        self.assertEqual(levels["data.Item"], levels["calc.rename"] - 1)

    def test_leaf_rule_gives_no_long_arrows_in_a_chain(self) -> None:
        metrics = measure_leaf_rule(self.graph)
        self.assertEqual(
            (metrics["layers"], metrics["max_arrow"], metrics["long_arrows"]), (3, 1, 0)
        )


if __name__ == "__main__":
    unittest.main()
