"""Layers and code categories, assigned to functions by name prefix."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

CATEGORIES = ("action", "calculation", "data")


@dataclass(frozen=True)
class Config:
    ignore: tuple[str, ...]
    layer_names: tuple[str, ...]
    layer_descriptions: tuple[str, ...]
    layer_prefixes: dict[str, int]
    category_prefixes: dict[str, str]

    @property
    def layer_count(self) -> int:
        return len(self.layer_names)

    def layer_of(self, qualname: str) -> int:
        return _longest(self.layer_prefixes, qualname)

    def category_of(self, qualname: str) -> str:
        return _longest(self.category_prefixes, qualname)

    def is_ignored(self, qualname: str) -> bool:
        return any(_covers(prefix, qualname) for prefix in self.ignore)

    def layer_name(self, number: int) -> str:
        return self.layer_names[self.layer_count - number]

    def layer_description(self, number: int) -> str:
        return self.layer_descriptions[self.layer_count - number]


def load_config(path: Path) -> Config:
    raw = json.loads(path.read_text())
    layers = raw["layers"]
    return Config(
        ignore=tuple(raw["ignore"]),
        layer_names=tuple(layer["name"] for layer in layers),
        layer_descriptions=tuple(layer.get("description", "") for layer in layers),
        layer_prefixes={
            prefix: len(layers) - position
            for position, layer in enumerate(layers)
            for prefix in layer["prefixes"]
        },
        category_prefixes={
            prefix: category
            for category in CATEGORIES
            for prefix in raw["categories"].get(category, [])
        },
    )


def _covers(prefix: str, qualname: str) -> bool:
    return qualname == prefix or qualname.startswith(prefix + ".")


def _longest(mapping: dict, qualname: str):
    matches = [prefix for prefix in mapping if _covers(prefix, qualname)]
    if not matches:
        raise KeyError(f"no layer or category for {qualname}")
    return mapping[max(matches, key=len)]
