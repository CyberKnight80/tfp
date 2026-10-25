"""Constructors are calculations: explicit arguments in, a new entity out."""

from __future__ import annotations

import json
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from dotmage_lite import constructors as make
from dotmage_lite.exceptions import RevisionConflictError
from dotmage_lite.models import Actor

NOW = datetime(2026, 10, 26, 12, 0, tzinfo=timezone.utc)
ALICE = Actor(account_id="acc", device_id="dev-1", user_id="alice")


class RevisionConstructorsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.env = make.new_environment("app-1", "prod", now=NOW)

    def test_first_push(self):
        rev = make.pushed_revision(
            self.env, ALICE, blob="b", content_hash="h", parent_rev=0, key_gen=1, now=NOW,
        )
        self.assertEqual((rev.rev_number, rev.parent_rev, rev.device_id), (1, None, "dev-1"))
        self.assertEqual(rev.created_at, NOW)
        self.assertEqual(self.env.latest_rev, 0, "constructor must not touch the environment")

    def test_push_on_stale_parent(self):
        with self.assertRaises(RevisionConflictError):
            make.pushed_revision(
                self.env, ALICE, blob="b", content_hash="h", parent_rev=3, key_gen=1, now=NOW,
            )

    def test_rollback_copies_source(self):
        source = make.pushed_revision(
            self.env, ALICE, blob="old", content_hash="h1", parent_rev=0, key_gen=2, now=NOW,
        )
        env = replace(self.env, latest_rev=5)
        rev = make.rollback_revision(env, source, ALICE, now=NOW)
        self.assertEqual((rev.rev_number, rev.parent_rev, rev.rollback_of), (6, 5, 1))
        self.assertEqual((rev.blob, rev.content_hash, rev.key_gen), ("old", "h1", 2))


class DeviceConstructorsTest(unittest.TestCase):
    def test_enrollment_device_is_unseen_and_belongs_to_caller(self):
        d = make.enrollment_device(ALICE, "desktop", token_hash="t", ttl=timedelta(hours=1), now=NOW)
        self.assertEqual(d.name, "enroll:desktop")
        self.assertEqual(d.token_expires_at, NOW + timedelta(hours=1))
        self.assertIsNone(d.last_seen_at)
        self.assertEqual(d.user_id, "alice")

    def test_ci_device_is_scoped(self):
        d = make.ci_device(ALICE, "shop", "prod", token_hash="t", refresh_hash="r",
                           ttl=timedelta(days=1), now=NOW)
        self.assertEqual((d.name, d.allowed_app, d.allowed_env), ("ci:shop/prod", "shop", "prod"))
        self.assertEqual(d.last_seen_at, NOW)


class TeamAndAuditConstructorsTest(unittest.TestCase):
    def test_invitation_stamps_key_gen_and_expiry(self):
        account = replace(make.new_account("hash", now=NOW), current_key_gen=3)
        owner = make.new_user(account.id, "alice", "owner", now=NOW)
        inv = make.new_invitation(account, owner, name="bob", role="viewer", redeem_hash="r",
                                  sealed_ak="s", ttl=timedelta(days=7), now=NOW)
        self.assertEqual((inv.key_gen, inv.status, inv.created_by), (3, "pending", owner.id))
        self.assertEqual(inv.expires_at, NOW + timedelta(days=7))

    def test_audit_event_meta_is_valid_json(self):
        event = make.audit_event("user.invited", ALICE, now=NOW, meta={"name": 'Bob "B" O\'Neil'})
        self.assertEqual(json.loads(event.meta), {"name": 'Bob "B" O\'Neil'})
        self.assertEqual((event.account_id, event.device_id, event.user_id), ("acc", "dev-1", "alice"))
        self.assertIsNone(make.audit_event("pull", ALICE, now=NOW).meta)


if __name__ == "__main__":
    unittest.main()
