"""Client side: merging, diffing and drift of `.env` contents."""

from __future__ import annotations

from typing import Iterable

from dotmage_lite import crypto


def merge_env(current: dict[str, str], updates: dict[str, str]) -> dict[str, str]:
    """`set`: a new dict, `current` is left untouched."""
    return {**current, **updates}


def without_keys(current: dict[str, str], keys: Iterable[str]) -> dict[str, str]:
    """`unset`: a new dict, `current` is left untouched."""
    dropped = set(keys)
    return {k: v for k, v in current.items() if k not in dropped}


def compute_diff(
    app: str,
    env: str,
    rev_a: int,
    rev_b: int,
    data_a: dict[str, str],
    data_b: dict[str, str],
) -> dict:
    """Compute a per-key diff going from ``rev_a`` (``data_a``) to ``rev_b`` (``data_b``)."""
    changes = []
    for key in sorted(set(data_a) | set(data_b)):
        in_a, in_b = key in data_a, key in data_b
        if in_a and not in_b:
            changes.append({"key": key, "kind": "removed", "old": data_a[key], "new": None})
        elif in_b and not in_a:
            changes.append({"key": key, "kind": "added", "old": None, "new": data_b[key]})
        elif data_a[key] != data_b[key]:
            changes.append({"key": key, "kind": "changed", "old": data_a[key], "new": data_b[key]})
        else:
            changes.append(
                {"key": key, "kind": "unchanged", "old": data_a[key], "new": data_b[key]}
            )
    return {"app": app, "env": env, "rev_a": rev_a, "rev_b": rev_b, "changes": changes}


def compute_drift(
    app: str,
    env: str,
    local: dict[str, str],
    remote_hash: str | None,
    remote_rev: int,
) -> dict:
    """Classify a local env against the latest remote revision (hash comparison)."""
    local_hash = crypto.content_hash(local)
    if remote_rev == 0:
        state = "no_remote"
    elif remote_hash is not None and remote_hash == local_hash:
        state = "synced"
    else:
        state = "diverged"
    return {
        "app": app,
        "env": env,
        "state": state,
        "local_hash": local_hash,
        "remote_hash": remote_hash,
        "remote_rev": remote_rev,
    }
