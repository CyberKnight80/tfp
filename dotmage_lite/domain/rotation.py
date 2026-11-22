"""Rules of account key rotation."""

from __future__ import annotations

from dotmage_lite.exceptions import (
    RotationConflictError,
    RotationIncompleteError,
    RotationNotActiveError,
)
from dotmage_lite.models import Account


def check_rotation_begin(account: Account, new_key_gen: int) -> bool:
    """Validate a rotate/begin request. True means an idempotent resume."""
    if account.rotation_new_gen is not None:
        if account.rotation_new_gen == new_key_gen:
            return True
        raise RotationConflictError(
            f"another rotation to gen {account.rotation_new_gen} is in progress"
        )
    if new_key_gen != account.current_key_gen + 1:
        raise RotationConflictError(f"new_key_gen must be {account.current_key_gen + 1}")
    return False


def check_rotation_blob(account: Account, key_gen: int) -> None:
    if account.rotation_new_gen is None:
        raise RotationNotActiveError()
    if key_gen != account.rotation_new_gen:
        raise RotationConflictError(f"key_gen must be {account.rotation_new_gen}")


def check_rotation_complete(account: Account, stale_count: int) -> int:
    """Returns the generation to cut over to."""
    if account.rotation_new_gen is None:
        raise RotationNotActiveError()
    if stale_count > 0:
        raise RotationIncompleteError(stale_count)
    return account.rotation_new_gen
