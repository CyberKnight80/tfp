"""General-purpose functional tools: they know nothing about dotMage."""

from __future__ import annotations

from typing import Callable, Hashable, Iterable, TypeVar

T = TypeVar("T")
K = TypeVar("K", bound=Hashable)


def index_by(items: Iterable[T], key: Callable[[T], K]) -> dict[K, T]:
    """`{key(item): item}`: the last item wins on equal keys."""
    return {key(item): item for item in items}
