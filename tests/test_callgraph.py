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
from tools.callgraph.focus import focus_dot, focus_graph, focus_metrics, package_metrics
from tools.callgraph.graph import build_graph
from tools.callgraph.index import build_index
from tools.callgraph.language import constructs, tool_calls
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


LOOPS_PACKAGE = {
    "names.py": """
        def names(items: list[str]) -> list[str]:
            result = []
            for item in items:
                result.append(item.strip())
            return result

        def upper(items: list[str]) -> list[str]:
            return list(map(str.upper, names(items)))

        def first(items: list[str]) -> str:
            return upper(items)[0]

        def bang() -> str:
            return "!"

        def shout(items: list[str]) -> str:
            return first(items) + bang()
    """,
}
LOOPS_CONFIG = {
    "ignore": [],
    "layers": [{"name": "all", "prefixes": ["names"]}],
    "categories": {"calculation": ["names"]},
}


def write_package(test: unittest.TestCase, files: dict, config: dict) -> tuple[Path, Path]:
    tmp = tempfile.TemporaryDirectory()
    test.addCleanup(tmp.cleanup)
    root = Path(tmp.name) / "pkg"
    root.mkdir()
    for name, source in files.items():
        (root / name).write_text(textwrap.dedent(source))
    (root / "__init__.py").write_text("")
    config_path = Path(tmp.name) / "layers.json"
    config_path.write_text(json.dumps(config))
    return root, config_path


class CallGraphTest(unittest.TestCase):
    def setUp(self) -> None:
        root, config_path = write_package(self, PACKAGE, CONFIG)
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


class FocusTest(unittest.TestCase):
    def setUp(self) -> None:
        root, config_path = write_package(self, LOOPS_PACKAGE, LOOPS_CONFIG)
        self.config = load_config(config_path)
        self.graph = build_graph(root, self.config)
        index = build_index(root)
        self.bodies = {name: d.node for name, d in index.functions.items()}

    def test_loop_and_in_place_change_are_found_but_annotations_are_not(self) -> None:
        self.assertEqual(constructs(self.bodies["names.names"]), {"цикл for", "изменение на месте"})

    def test_tools_are_calls_by_plain_name(self) -> None:
        self.assertEqual(tool_calls(self.bodies["names.upper"]), ["list", "map"])
        self.assertEqual(constructs(self.bodies["names.upper"]), set())

    def test_focus_keeps_every_caller_and_callee_of_a_target(self) -> None:
        focus = focus_graph(self.graph, self.bodies, ["names.upper"], set())
        project = {name for name in focus.graph.nodes if name.startswith("names.")}
        self.assertEqual(project, {"names.names", "names.upper", "names.first", "names.shout"})

    def test_caller_depth_limits_callers_of_every_target(self) -> None:
        focus = focus_graph(self.graph, self.bodies, ["names.names"], set(), caller_depth=2)
        self.assertIn("names.first", focus.graph.nodes)
        self.assertNotIn("names.shout", focus.graph.nodes)

    def test_language_is_drawn_only_below_the_targets(self) -> None:
        focus = focus_graph(self.graph, self.bodies, ["names.upper"], set())
        self.assertNotIn(("names.first", "lang:индекс x[k]"), focus.graph.edges)
        self.assertIn(("names.names", "lang:цикл for"), focus.graph.edges)

    def test_shallow_target_keeps_only_direct_callers(self) -> None:
        focus = focus_graph(self.graph, self.bodies, ["names.upper"], {"names.upper"})
        self.assertNotIn("names.shout", focus.graph.nodes)
        self.assertIn("names.first", focus.graph.nodes)

    def test_levels_start_from_the_language(self) -> None:
        focus = focus_graph(self.graph, self.bodies, ["names.upper"], set())
        self.assertEqual(focus.levels["lang:цикл for"], 0)
        self.assertEqual(focus.levels["names.names"], 1)
        self.assertEqual(focus.levels["names.upper"], 2)

    def test_a_function_that_calls_nothing_stays_above_the_language(self) -> None:
        focus = focus_graph(self.graph, self.bodies, ["names.bang"], set())
        self.assertEqual(focus.levels["names.bang"], 1)
        self.assertEqual(focus.levels["names.shout"], 2)

    def test_metrics_count_looping_functions_and_tool_calls(self) -> None:
        metrics = package_metrics(self.bodies)
        self.assertEqual(metrics["functions_with_loops"], 1)
        self.assertEqual(metrics["tool_calls"], {"list": 1, "map": 1})
        focus = focus_graph(self.graph, self.bodies, ["names.upper"], set())
        summary = focus_metrics(focus)["targets"]["names.upper"]
        self.assertEqual(summary, {"level": 2, "constructs": [], "tools": ["list", "map"]})

    def test_dot_marks_targets(self) -> None:
        focus = focus_graph(self.graph, self.bodies, ["names.upper"], set())
        dot = focus_dot(focus, self.config)
        self.assertIn('"names.upper" [label=<<FONT POINT-SIZE="19" COLOR="#5F5F5F">names</FONT><BR/>upper>', dot)
        self.assertIn("penwidth=5", dot)


if __name__ == "__main__":
    unittest.main()
