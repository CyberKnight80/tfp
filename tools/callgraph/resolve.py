"""Calls between the functions of a package, resolved statically.

Receivers are typed from annotations, `self.x = ...` assignments in methods
and constructor calls, which is enough for a codebase that annotates its
dependencies.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

from tools.callgraph.index import Definition, Index


@dataclass(frozen=True)
class Context:
    module: str
    cls: str | None
    types: dict[str, str]


class Resolver:
    def __init__(self, index: Index) -> None:
        self.index = index
        self.unresolved: set[tuple[str, str]] = set()
        self._learn_class_fields()
        for _ in range(2):
            for definition in index.functions.values():
                self._learn(definition)

    def infer(self, expr: ast.expr, ctx: Context) -> str | None:
        match expr:
            case ast.Name(id="self"):
                return ctx.cls
            case ast.Name(id=name):
                return ctx.types.get(name) or self._class_named(name, ctx)
            case ast.IfExp(body=body, orelse=orelse):
                return self.infer(body, ctx) or self.infer(orelse, ctx)
            case ast.Attribute(value=value, attr=attr):
                owner = self.infer(value, ctx)
                return self.index.attr_type(owner, attr) if owner else None
            case ast.Call(func=ast.Name(id="super")):
                bases = self.index.classes[ctx.cls].bases if ctx.cls else []
                return bases[0] if bases else None
            case ast.Call(func=func):
                return self._returned(func, ctx)
        return None

    def edges(self, qualname: str) -> set[str]:
        if qualname in self.index.functions:
            definition = self.index.functions[qualname]
            visitor = _Edges(self, self.context(definition))
            visitor.visit(definition.node)
        else:
            info = self.index.classes[qualname]
            visitor = _Edges(self, Context(info.module, qualname, {}))
            for stmt in info.node.body:
                if not isinstance(stmt, ast.FunctionDef):
                    visitor.visit(stmt)
        return visitor.targets

    def context(self, definition: Definition) -> Context:
        ctx = Context(definition.module, definition.owner, {})
        args = definition.node.args
        for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs]:
            if arg.annotation and (
                cls := self.index.class_of(definition.module, arg.annotation)
            ):
                ctx.types[arg.arg] = cls
        for _ in range(2):
            for stmt in ast.walk(definition.node):
                self._remember(stmt, ctx)
        return ctx

    def constructor(self, cls: str) -> str:
        return self.index.find_method(cls, "__init__") or cls

    def _class_named(self, name: str, ctx: Context) -> str | None:
        found = self.index.lookup(ctx.module, name)
        return found if found in self.index.classes else None

    def _learn_class_fields(self) -> None:
        for info in self.index.classes.values():
            for stmt in info.node.body:
                if isinstance(stmt, ast.AnnAssign) and isinstance(
                    stmt.target, ast.Name
                ):
                    if cls := self.index.class_of(info.module, stmt.annotation):
                        info.attrs[stmt.target.id] = cls

    def _returned(self, func: ast.expr, ctx: Context) -> str | None:
        if isinstance(func, ast.Subscript):
            func = func.value
        if isinstance(func, ast.Name):
            found = self.index.lookup(ctx.module, func.id)
            return (
                found if found in self.index.classes else self.index.returns.get(found)
            )
        if isinstance(func, ast.Attribute):
            owner = self.infer(func.value, ctx)
            method = owner and self.index.find_method(owner, func.attr)
            return self.index.returns.get(method)
        return None

    def _remember(self, stmt: ast.AST, ctx: Context) -> None:
        match stmt:
            case ast.Assign(targets=[ast.Name(id=name)], value=value):
                found = self.infer(value, ctx)
            case ast.AnnAssign(target=ast.Name(id=name), annotation=note, value=value):
                found = self.index.class_of(ctx.module, note) or (
                    value and self.infer(value, ctx)
                )
            case _:
                return
        if found:
            ctx.types[name] = found

    def _learn(self, definition: Definition) -> None:
        if definition.owner is None:
            return
        attrs = self.index.classes[definition.owner].attrs
        ctx = self.context(definition)
        for stmt in ast.walk(definition.node):
            match stmt:
                case ast.Assign(
                    targets=[ast.Attribute(value=ast.Name(id="self"), attr=name)],
                    value=value,
                ):
                    found = self.infer(value, ctx)
                case ast.AnnAssign(
                    target=ast.Attribute(value=ast.Name(id="self"), attr=name),
                    annotation=note,
                    value=value,
                ):
                    found = self.index.class_of(ctx.module, note) or (
                        value and self.infer(value, ctx)
                    )
                case _:
                    continue
            if found:
                attrs.setdefault(name, found)


class _Edges(ast.NodeVisitor):
    def __init__(self, resolver: Resolver, ctx: Context) -> None:
        self.resolver = resolver
        self.index = resolver.index
        self.ctx = ctx
        self.targets: set[str] = set()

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

    def visit_Subscript(self, node: ast.Subscript) -> None:
        self.visit(node.value)
        if not self.index.class_of(self.ctx.module, node.value):
            self.visit(node.slice)

    def visit_Name(self, node: ast.Name) -> None:
        if isinstance(node.ctx, ast.Load):
            self._add(self.index.lookup(self.ctx.module, node.id))

    def visit_Attribute(self, node: ast.Attribute) -> None:
        self.generic_visit(node)
        self._add(self._attribute_target(node))

    def _attribute_target(self, node: ast.Attribute) -> str | None:
        if isinstance(node.value, ast.Name):
            base = self.index.lookup(self.ctx.module, node.value.id)
            if base in self.index.modules:
                target = f"{base}.{node.attr}"
                return target if self.index.defines(target) else None
        owner = self.resolver.infer(node.value, self.ctx)
        if owner is None:
            self._note_unresolved(node)
            return None
        return self.index.find_method(owner, node.attr)

    def _note_unresolved(self, node: ast.Attribute) -> None:
        methods = {
            name for info in self.index.classes.values() for name in info.methods
        }
        if node.attr in methods:
            self.resolver.unresolved.add((self.ctx.module, node.attr))

    def _add(self, target: str | None) -> None:
        if target in self.index.classes:
            target = self.resolver.constructor(target)
        if target in self.index.functions or target in self.index.classes:
            self.targets.add(target)
