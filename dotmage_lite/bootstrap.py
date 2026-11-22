"""Composition root: the one place that picks storage, clock and randomness."""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from dotmage_lite.api import Api
from dotmage_lite.db import InMemoryDB
from dotmage_lite.settings import Settings, utc_now
from dotmage_lite.tokens import TokenGenerator


def create_api(
    *,
    clock: Callable[[], datetime] = utc_now,
    settings: Settings = Settings(),
    tokens: TokenGenerator = TokenGenerator(),
) -> Api:
    return Api(InMemoryDB(), clock=clock, settings=settings, tokens=tokens)
