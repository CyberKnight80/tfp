"""Generic lookups over collections: the simplest layer of the domain."""

from __future__ import annotations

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
    selected = [item for item in items if matches(item, criteria)]
    if order_by is not None:
        selected.sort(key=lambda item: getattr(item, order_by))
    return selected
