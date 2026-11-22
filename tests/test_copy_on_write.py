"""Copy-on-write: entities are immutable values, changes produce new values."""

from __future__ import annotations

import dataclasses
import unittest
from datetime import datetime, timezone

from dotmage_lite import constructors as make
from dotmage_lite import crypto
from dotmage_lite.api import Api
from dotmage_lite.client import DotMage
from dotmage_lite.db import InMemoryDB
from dotmage_lite.domain import team, updates

NOW = datetime(2026, 10, 26, 12, 0, tzinfo=timezone.utc)


class ImmutabilityTest(unittest.TestCase):
    def test_entities_cannot_be_mutated_in_place(self):
        env = make.new_environment("app", "prod", now=NOW)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            env.latest_rev = 5

    def test_updates_return_new_values_and_keep_the_old_ones(self):
        env = make.new_environment("app", "prod", now=NOW)
        later = datetime(2026, 10, 27, tzinfo=timezone.utc)
        newer = updates.with_latest_rev(env, 3, later)
        self.assertEqual((env.latest_rev, env.updated_at), (0, NOW))
        self.assertEqual((newer.latest_rev, newer.updated_at, newer.id), (3, later, env.id))

    def test_invitation_lifecycle(self):
        account = make.new_account("h", now=NOW)
        owner = make.new_user(account.id, "alice", "owner", now=NOW)
        pending = make.new_invitation(account, owner, name="bob", role="editor",
                                      redeem_hash="r", sealed_ak="sealed",
                                      ttl=team.REDEEM_GRACE * 100, now=NOW)
        redeeming = updates.redeeming(pending, NOW)
        burnt = updates.used(redeeming)
        self.assertEqual([i.status for i in (pending, redeeming, burnt)],
                         ["pending", "redeeming", "used"])
        self.assertEqual(redeeming.expires_at, NOW + team.REDEEM_GRACE)
        self.assertEqual((pending.sealed_ak, burnt.sealed_ak), ("sealed", None))


class SnapshotTest(unittest.TestCase):
    """A value read from the store is a stable snapshot: later writes do not
    change it behind the reader's back (they did when entities were mutable)."""

    def test_snapshot_survives_push(self):
        api = Api(InMemoryDB())
        secret = api.init_account("alice")["bootstrap_secret"]
        alice = DotMage(api, "alice-laptop")
        alice.bootstrap(secret, crypto.generate_account_key())
        alice.create_app("shop")
        alice.create_env("shop", "prod")

        (env_before,) = api.db.environments.values()
        alice.push("shop", "prod", {"A": "1"})
        (env_after,) = api.db.environments.values()

        self.assertEqual(env_before.latest_rev, 0)
        self.assertEqual(env_after.latest_rev, 1)
        self.assertEqual(env_before.id, env_after.id)


if __name__ == "__main__":
    unittest.main()
