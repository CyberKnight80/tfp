"""Rules of revisions: numbering, key generation, rollback targets."""

from __future__ import annotations

from dotmage_lite.exceptions import (
    BadRevisionError,
    RevisionConflictError,
    RevisionNotFoundError,
    RotationInProgressError,
)
from dotmage_lite.models import Account


def writable_key_gen(account: Account | None) -> int:
    """Writes are refused while a key rotation is in progress (spec L.2).

    Returns the key generation new blobs must be stamped with.
    """
    if account is None:
        return 1
    if account.rotation_new_gen is not None:
        raise RotationInProgressError()
    return account.current_key_gen


def next_rev_number(latest_rev: int, parent_rev: int) -> int:
    """Optimistic concurrency: a push must be based on the latest revision."""
    if parent_rev != latest_rev:
        raise RevisionConflictError(latest_rev, parent_rev)
    return latest_rev + 1


def stored_parent_rev(parent_rev: int) -> int | None:
    return parent_rev if parent_rev > 0 else None


def resolve_rev_number(rev: str, latest_rev: int) -> int:
    """`"last"` or a number -> a concrete revision number."""
    if rev == "last":
        rev_number = latest_rev
    else:
        try:
            rev_number = int(rev)
        except ValueError:
            raise BadRevisionError(rev)
    if rev_number == 0:
        raise RevisionNotFoundError()
    return rev_number
