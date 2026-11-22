"""Index of a package: its modules, functions, classes and imports."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Definition:
    qualname: str
    module: str
    node: ast.FunctionDef
    owner: str | None


@dataclass
class ClassInfo:
    qualname: str
    module: str
    node: ast.ClassDef
    bases: list[str] = field(default_factory=list)
    methods: dict[str, str] = field(default_factory=dict)
    attrs: dict[str, str] = field(default_factory=dict)


@dataclass
class Index:
    package: str
    modules: dict[str, ast.Module] = field(default_factory=dict)
    imports: dict[str, dict[str, str]] = field(default_factory=dict)
    functions: dict[str, Definition] = field(default_factory=dict)
    classes: dict[str, ClassInfo] = field(default_factory=dict)
    returns: dict[str, str] = field(default_factory=dict)

    def defines(self, qualname: str) -> bool:
        return (
            qualname in self.functions
            or qualname in self.classes
            or qualname in self.modules
        )

    def lookup(self, module: str, name: str) -> str | None:
        target = self.imports[module].get(name, f"{module}.{name}")
        return target if self.defines(target) else None

    def class_of(self, module: str, expr: ast.expr) -> str | None:
        match expr:
            case ast.Name(id=name):
                found = self.lookup(module, name)
            case ast.Attribute(value=ast.Name(id=name), attr=attr):
                found = f"{self.lookup(module, name)}.{attr}"
            case ast.Subscript(value=value):
                return self.class_of(module, value)
            case ast.BinOp(left=left, right=right):
                return self.class_of(module, left) or self.class_of(module, right)
            case _:
                return None
        return found if found in self.classes else None

    def mro(self, cls: str) -> list[str]:
        order, queue = [], [cls]
        while queue:
            current = queue.pop(0)
            if current not in order:
                order.append(current)
                queue.extend(self.classes[current].bases)
        return order

    def find_method(self, cls: str, name: str) -> str | None:
        return next(
            (
                self.classes[c].methods[name]
                for c in self.mro(cls)
                if name in self.classes[c].methods
            ),
            None,
        )

    def attr_type(self, cls: str, name: str) -> str | None:
        return next(
            (
                self.classes[c].attrs[name]
                for c in self.mro(cls)
                if name in self.classes[c].attrs
            ),
            None,
        )


def build_index(root: Path) -> Index:
    index = Index(root.name)
    for path in sorted(root.rglob("*.py")):
        if name := _module_name(path.relative_to(root)):
            index.modules[name] = ast.parse(path.read_text())
    for name, tree in index.modules.items():
        index.imports[name] = _imports(tree, index.package)
        _define(index, name, tree)
    _link(index)
    return index


def _module_name(path: Path) -> str:
    parts = list(path.with_suffix("").parts)
    return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)


def _imports(tree: ast.Module, package: str) -> dict[str, str]:
    found = {}
    for stmt in tree.body:
        if (
            isinstance(stmt, ast.ImportFrom)
            and stmt.module
            and stmt.module.split(".")[0] == package
        ):
            base = stmt.module.removeprefix(package).removeprefix(".")
            for alias in stmt.names:
                found[alias.asname or alias.name] = (
                    f"{base}.{alias.name}" if base else alias.name
                )
    return found


def _define(index: Index, module: str, tree: ast.Module) -> None:
    for stmt in tree.body:
        if isinstance(stmt, ast.FunctionDef):
            qualname = f"{module}.{stmt.name}"
            index.functions[qualname] = Definition(qualname, module, stmt, None)
        elif isinstance(stmt, ast.ClassDef):
            info = index.classes[f"{module}.{stmt.name}"] = ClassInfo(
                f"{module}.{stmt.name}", module, stmt
            )
            for item in filter(lambda s: isinstance(s, ast.FunctionDef), stmt.body):
                qualname = f"{info.qualname}.{item.name}"
                info.methods[item.name] = qualname
                index.functions[qualname] = Definition(
                    qualname, module, item, info.qualname
                )


def _link(index: Index) -> None:
    for info in index.classes.values():
        bases = (index.class_of(info.module, base) for base in info.node.bases)
        info.bases = [base for base in bases if base]
    for definition in index.functions.values():
        if definition.node.returns and (
            cls := index.class_of(definition.module, definition.node.returns)
        ):
            index.returns[definition.qualname] = cls
