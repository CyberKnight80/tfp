"""Unit tests for calculations: no database, no clock, no setUp — just inputs and outputs."""

from __future__ import annotations

import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone

from dotmage_lite.domain import access, envdiff, query, revisions, rotation, team, views
from dotmage_lite.exceptions import (
    BadRevisionError,
    DeviceRevokedError,
    DeviceScopeError,
    InvitationInvalidError,
    LastOwnerError,
    NotAnOwnerError,
    RevisionConflictError,
    RevisionNotFoundError,
    RoleForbiddenError,
    RotationConflictError,
    RotationIncompleteError,
    RotationInProgressError,
    RotationNotActiveError,
    TokenExpiredError,
)
from dotmage_lite.models import (
    Account,
    App,
    AuditLog,
    Device,
    Environment,
    Invitation,
    Revision,
    User,
)
from dotmage_lite.tokens import sha256_hash

NOW = datetime(2026, 10, 26, 12, 0, tzinfo=timezone.utc)


def device(**kw) -> Device:
    base = dict(account_id="acc", name="d", token_hash="h",
                token_expires_at=NOW + timedelta(days=1), created_at=NOW)
    return Device(**{**base, **kw})


def user(name: str, role: str = "editor", status: str = "active") -> User:
    return User(account_id="acc", name=name, role=role, status=status, id=name, created_at=NOW)


class RevisionCalculationsTest(unittest.TestCase):
    def test_next_rev_number(self):
        self.assertEqual(revisions.next_rev_number(0, 0), 1)
        self.assertEqual(revisions.next_rev_number(4, 4), 5)
        with self.assertRaises(RevisionConflictError):
            revisions.next_rev_number(4, 3)

    def test_stored_parent_rev(self):
        self.assertIsNone(revisions.stored_parent_rev(0))
        self.assertEqual(revisions.stored_parent_rev(3), 3)

    def test_resolve_rev_number(self):
        self.assertEqual(revisions.resolve_rev_number("last", 7), 7)
        self.assertEqual(revisions.resolve_rev_number("2", 7), 2)
        with self.assertRaises(BadRevisionError):
            revisions.resolve_rev_number("head", 7)
        with self.assertRaises(RevisionNotFoundError):
            revisions.resolve_rev_number("last", 0)

    def test_writable_key_gen(self):
        account = Account(bootstrap_secret_hash="x", created_at=NOW, current_key_gen=3)
        self.assertEqual(revisions.writable_key_gen(account), 3)
        self.assertEqual(revisions.writable_key_gen(None), 1)
        rotating = replace(account, rotation_new_gen=4)
        with self.assertRaises(RotationInProgressError):
            revisions.writable_key_gen(rotating)


class TtlTest(unittest.TestCase):
    def test_one_parse_ttl_accepts_both_old_formats(self):
        # formats of the former device_service._parse_ttl (seconds, regex)
        self.assertEqual(access.parse_ttl("90"), timedelta(seconds=90))
        self.assertEqual(access.parse_ttl("2 h"), timedelta(hours=2))
        # formats of the former user_service._parse_ttl (timedelta, endswith)
        self.assertEqual(access.parse_ttl("1d"), timedelta(days=1))
        self.assertEqual(access.parse_ttl("15M"), timedelta(minutes=15))
        with self.assertRaises(ValueError):
            access.parse_ttl("soon")


class GenericHelpersTest(unittest.TestCase):
    def test_required(self):
        self.assertEqual(query.required(0, KeyError()), 0)
        with self.assertRaises(KeyError):
            query.required(None, KeyError())

    def test_find_and_filter_where(self):
        people = [user("bob"), user("alice", "owner"), user("carol", "owner", status="removed")]
        self.assertEqual(query.find_where(people, role="owner").name, "alice")
        self.assertIsNone(query.find_where(people, role="viewer"))
        owners = query.filter_where(people, role="owner", order_by="name")
        self.assertEqual([u.name for u in owners], ["alice", "carol"])

    def test_acting_user_falls_back_to_owner(self):
        alice, bob = user("alice", "owner"), user("bob")
        self.assertIs(access.acting_user("bob", [alice, bob]), bob)
        self.assertIs(access.acting_user(None, [alice, bob]), alice)
        self.assertIs(access.acting_user("ghost", [alice, bob]), alice)

    def test_check_role(self):
        access.check_role(user("a", "owner"), "owner")
        access.check_role(user("e", "editor"), "editor")
        access.check_role(None, "owner")
        with self.assertRaises(RoleForbiddenError):
            access.check_role(user("v", "viewer"), "editor")
        with self.assertRaises(NotAnOwnerError):
            access.check_role(user("e", "editor"), "owner")


class DeviceCalculationsTest(unittest.TestCase):
    def test_check_device_usable(self):
        access.check_device_usable(device(), NOW)
        with self.assertRaises(TokenExpiredError):
            access.check_device_usable(device(token_expires_at=NOW - timedelta(seconds=1)), NOW)
        with self.assertRaises(DeviceRevokedError):
            access.check_device_usable(device(revoked_at=NOW), NOW)

    def test_check_device_scope(self):
        ci = device(allowed_app="shop", allowed_env="prod")
        access.check_device_scope(ci, "shop", "prod")
        access.check_device_scope(device(), "anything", "else")
        with self.assertRaises(DeviceScopeError):
            access.check_device_scope(ci, "shop", "dev")
        with self.assertRaises(DeviceScopeError):
            access.check_device_scope(ci, "blog", "prod")

    def test_devices_to_revoke(self):
        mine = device(user_id="bob")
        revoked = device(user_id="bob", revoked_at=NOW)
        other = device(user_id="alice")
        self.assertEqual(team.devices_to_revoke([mine, revoked, other], "bob"), [mine])


class TeamCalculationsTest(unittest.TestCase):
    def invitation(self, **kw) -> Invitation:
        base = dict(account_id="acc", name="bob", redeem_hash=sha256_hash("s3cret"),
                    expires_at=NOW + timedelta(hours=1), created_at=NOW)
        return Invitation(**{**base, **kw})

    def test_check_invitation(self):
        inv = self.invitation()
        self.assertIs(team.check_invitation(inv, "s3cret", NOW), inv)
        for bad in (
            None,
            self.invitation(status="used"),
            self.invitation(expires_at=NOW - timedelta(seconds=1)),
        ):
            with self.assertRaises(InvitationInvalidError):
                team.check_invitation(bad, "s3cret", NOW)
        with self.assertRaises(InvitationInvalidError):
            team.check_invitation(inv, "wrong", NOW)

    def test_invitation_expiry_is_testable_with_explicit_now(self):
        inv = self.invitation()
        later = NOW + timedelta(hours=2)
        self.assertEqual(team.invitation_status(inv, NOW), "pending")
        self.assertEqual(team.invitation_status(inv, later), "expired")
        with self.assertRaises(InvitationInvalidError):
            team.check_invitation(inv, "s3cret", later)

    def test_redeeming_expiry(self):
        self.assertEqual(team.redeeming_expiry(NOW + timedelta(days=1), NOW), NOW + team.REDEEM_GRACE)
        soon = NOW + timedelta(minutes=5)
        self.assertEqual(team.redeeming_expiry(soon, NOW), soon)

    def test_last_owner_rules(self):
        alice, bob = user("alice", "owner"), user("bob", "editor")
        with self.assertRaises(LastOwnerError):
            team.check_not_last_owner(alice, [alice, bob], "editor")
        with self.assertRaises(LastOwnerError):
            team.check_not_last_owner(alice, [alice, bob])
        team.check_not_last_owner(alice, [alice, bob], "owner")
        team.check_not_last_owner(bob, [alice, bob])
        carol = user("carol", "owner")
        team.check_not_last_owner(alice, [alice, bob, carol], "viewer")
        gone = user("carol", "owner", status="removed")
        with self.assertRaises(LastOwnerError):
            team.check_not_last_owner(alice, [alice, gone])

    def test_owner_of(self):
        self.assertIsNone(access.owner_of([user("bob")]))
        alice = user("alice", "owner")
        self.assertIs(access.owner_of([user("bob"), alice]), alice)
        older = replace(user("carol", "owner"), created_at=NOW - timedelta(days=1))
        self.assertIs(access.owner_of([alice, older]), older)
        self.assertIs(access.owner_of([alice, replace(older, status="removed")]), alice)


class RotationCalculationsTest(unittest.TestCase):
    def test_begin(self):
        idle = Account(bootstrap_secret_hash="x", created_at=NOW)
        self.assertFalse(rotation.check_rotation_begin(idle, 2))
        with self.assertRaises(RotationConflictError):
            rotation.check_rotation_begin(idle, 3)
        running = replace(idle, rotation_new_gen=2)
        self.assertTrue(rotation.check_rotation_begin(running, 2))
        with self.assertRaises(RotationConflictError):
            rotation.check_rotation_begin(running, 5)

    def test_blob_and_complete(self):
        idle = Account(bootstrap_secret_hash="x", created_at=NOW)
        running = replace(idle, rotation_new_gen=2)
        with self.assertRaises(RotationNotActiveError):
            rotation.check_rotation_blob(idle, 2)
        with self.assertRaises(RotationConflictError):
            rotation.check_rotation_blob(running, 3)
        rotation.check_rotation_blob(running, 2)
        with self.assertRaises(RotationIncompleteError):
            rotation.check_rotation_complete(running, 1)
        self.assertEqual(rotation.check_rotation_complete(running, 0), 2)


class StaleRevisionsTest(unittest.TestCase):
    def setUp(self) -> None:
        def app(name: str, account_id: str = "acc") -> App:
            return App(account_id=account_id, name=name, created_at=NOW, updated_at=NOW, id=name)

        def env(app: App, name: str) -> Environment:
            return Environment(app_id=app.id, name=name, created_at=NOW, updated_at=NOW)

        self.apps = (app("web"), app("api"), app("alien", account_id="other"))
        web, api, alien = self.apps
        self.envs = (env(web, "prod"), env(api, "dev"), env(alien, "prod"))

    def revision(self, env: Environment, number: int, key_gen: int) -> Revision:
        return Revision(
            environment_id=env.id, rev_number=number, blob="b", device_id="d",
            created_at=NOW, key_gen=key_gen,
        )

    def test_old_revisions_of_the_account_by_app_env_and_number(self):
        web_prod, api_dev, alien_prod = self.envs
        revisions = (
            self.revision(web_prod, 2, 1),
            self.revision(web_prod, 1, 1),
            self.revision(api_dev, 2, 2),
            self.revision(api_dev, 1, 1),
            self.revision(alien_prod, 1, 1),
        )
        stale = rotation.stale_revisions(revisions, self.envs, self.apps, "acc", 2)
        found = [(s.app.name, s.env.name, s.revision.rev_number) for s in stale]
        self.assertEqual(found, [("api", "dev", 1), ("web", "prod", 1), ("web", "prod", 2)])

    def test_nothing_is_stale_once_every_blob_has_the_new_key(self):
        revisions = (self.revision(self.envs[0], 1, 2),)
        self.assertEqual(rotation.stale_revisions(revisions, self.envs, self.apps, "acc", 2), [])


class AuditAndClientCalculationsTest(unittest.TestCase):
    def test_audit_feed(self):
        events = [
            AuditLog(account_id="acc", action="push", created_at=NOW, app_name="shop", env_name="prod"),
            AuditLog(account_id="acc", action="push", created_at=NOW, app_name="shop", env_name="dev"),
            AuditLog(account_id="acc", action="app.created", created_at=NOW, app_name="blog"),
        ]
        bob = user("bob")
        events[0] = replace(events[0], user_id=bob.id)

        def feed(**filters) -> list[str]:
            return [event["id"] for event in views.audit_feed(events, [bob], **filters)]

        self.assertEqual(feed(), [e.id for e in events[::-1]])
        self.assertEqual(feed(app_name="shop"), [events[1].id, events[0].id])
        self.assertEqual(feed(env_name="prod"), [events[0].id])
        self.assertEqual(feed(app_name="shop", env_name="dev"), [events[1].id])
        self.assertEqual(feed(limit=1), [events[2].id])
        self.assertEqual(views.audit_feed(events, [bob], env_name="prod")[0]["user"], "bob")
        self.assertIsNone(views.audit_feed(events, [bob], limit=1)[0]["user"])

    def test_merge_and_unset_do_not_mutate(self):
        current = {"A": "1", "B": "2"}
        self.assertEqual(envdiff.merge_env(current, {"B": "3"}), {"A": "1", "B": "3"})
        self.assertEqual(envdiff.without_keys(current, ["A", "Z"]), {"B": "2"})
        self.assertEqual(current, {"A": "1", "B": "2"})

    def test_iso(self):
        self.assertIsNone(views.iso(None))
        self.assertEqual(views.iso(datetime(2026, 1, 2, 3, 4, 5)), "2026-01-02T03:04:05Z")
        self.assertEqual(views.iso(NOW), "2026-10-26T12:00:00Z")
        msk = timezone(timedelta(hours=3))
        self.assertEqual(views.iso(datetime(2026, 1, 2, 3, 0, tzinfo=msk)), "2026-01-02T00:00:00Z")


if __name__ == "__main__":
    unittest.main()
