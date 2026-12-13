"""Language constructs and standard functional tools used in a function body."""

from __future__ import annotations

import ast

LOOPS = {
    ast.For: "цикл for",
    ast.While: "цикл while",
    ast.ListComp: "включение […]",
    ast.SetComp: "включение […]",
    ast.DictComp: "включение […]",
    ast.GeneratorExp: "генератор (…)",
}
INDEX, SLICE, STORE = "индекс x[k]", "срез x[a:b]", "запись x[k] = v"
IN_PLACE, ACCUMULATE = "изменение на месте", "накопление x += …"
MUTATORS = {"append", "extend", "insert", "pop", "sort"}
TOOLS = (
    "map",
    "filter",
    "reduce",
    "sorted",
    "reversed",
    "min",
    "max",
    "sum",
    "any",
    "all",
    "next",
    "zip",
    "enumerate",
    "range",
    "islice",
    "dict",
    "list",
)


def constructs(node: ast.FunctionDef) -> set[str]:
    """Loops, subscripts and in-place changes; type annotations are not code."""
    visitor = _Visitor()
    visitor.visit(node)
    return visitor.constructs


def tool_calls(node: ast.FunctionDef, tools: tuple[str, ...] = TOOLS) -> list[str]:
    """Calls of standard tools by plain name, in order of appearance."""
    visitor = _Visitor()
    visitor.visit(node)
    return [name for name in visitor.calls if name in tools]


class _Visitor(ast.NodeVisitor):
    def __init__(self) -> None:
        self.constructs: set[str] = set()
        self.calls: list[str] = []

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        for default in [*node.args.defaults, *node.args.kw_defaults]:
            if default:
                self.visit(default)
        for stmt in node.body:
            self.visit(stmt)

    def visit_arg(self, node: ast.arg) -> None:
        pass

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        self.visit(node.target)
        if node.value:
            self.visit(node.value)

    def generic_visit(self, node: ast.AST) -> None:
        if type(node) in LOOPS:
            self.constructs.add(LOOPS[type(node)])
        super().generic_visit(node)

    def visit_AugAssign(self, node: ast.AugAssign) -> None:
        self.constructs.add(ACCUMULATE)
        self.generic_visit(node)

    def visit_Subscript(self, node: ast.Subscript) -> None:
        if _is_generic_type(node):
            return
        if not isinstance(node.ctx, ast.Load):
            self.constructs.add(STORE)
        elif isinstance(node.slice, ast.Slice):
            self.constructs.add(SLICE)
        else:
            self.constructs.add(INDEX)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        match node.func:
            case ast.Name(id=name):
                self.calls.append(name)
            case ast.Attribute(attr=attr) if attr in MUTATORS:
                self.constructs.add(IN_PLACE)
        self.generic_visit(node)


def _is_generic_type(node: ast.Subscript) -> bool:
    """`Repository[Device](...)`: a class parametrised by a type, not an index."""
    return isinstance(node.value, ast.Name) and node.value.id[:1].isupper()
