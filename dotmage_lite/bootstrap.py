"""Composition root: the one place that picks the storage and builds the system."""

from __future__ import annotations

from dotmage_lite.api import Api
from dotmage_lite.db import InMemoryDB


def create_api() -> Api:
    return Api(InMemoryDB())
