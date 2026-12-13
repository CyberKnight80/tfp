"""Generic lookups over collections: the simplest layer of the domain."""

from __future__ import annotations

from functools import partial
from operator import attrgetter
from typing import Iterable, TypeVar

T = TypeVar("T")


def required(value: T | None, error: Exception) -> T:
    """`value`, or `error` if there is nothing: replaces a dozen
    `x = repo.get(...); if x is None: raise XNotFound()` blocks."""
    if value is None:
        raise error
    return value


def matches(entity: object, criteria: dict) -> bool:
    return all(getattr(entity, field) == value for field, value in criteria.items())


def find_where(items: Iterable[T], **criteria) -> T | None:
    return next((item for item in items if matches(item, criteria)), None)


def filter_where(items: Iterable[T], *, order_by: str | None = None, **criteria) -> list[T]:
    selected = filter(partial(matches, criteria=criteria), items)
    return sorted(selected, key=attrgetter(order_by)) if order_by is not None else list(selected)
