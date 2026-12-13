"""Functions assembled from functional tools stay assembled.

The rule of the seminar: the body calls at least two different tools and has
no loops, comprehensions, generator expressions, subscripts or in-place
changes. `list(...)` only materialises a result and is not counted as a tool.
"""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

from tools.callgraph.language import TOOLS, constructs, tool_calls

PACKAGE = Path(__file__).resolve().parent.parent / "dotmage_lite"
OWN_TOOLS = ("index_by",)
ASSEMBLED = (
    ("domain/rotation.py", "stale_revisions"),
    ("domain/views.py", "audit_feed"),
    ("dotenv.py", "parse"),
    ("domain/access.py", "owner_of"),
    ("domain/query.py", "filter_where"),
)


def body(path: str, name: str) -> ast.FunctionDef:
    tree = ast.parse((PACKAGE / path).read_text())
    return next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)


class AssembledTest(unittest.TestCase):
    def test_no_loops_subscripts_or_in_place_changes(self) -> None:
        for path, name in ASSEMBLED:
            with self.subTest(name):
                self.assertEqual(constructs(body(path, name)), set())

    def test_at_least_two_different_tools(self) -> None:
        tools = tuple(t for t in TOOLS if t != "list") + OWN_TOOLS
        for path, name in ASSEMBLED:
            with self.subTest(name):
                self.assertGreaterEqual(len(set(tool_calls(body(path, name), tools))), 2)


if __name__ == "__main__":
    unittest.main()
