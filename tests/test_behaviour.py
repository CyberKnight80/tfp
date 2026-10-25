"""Characterization tests: pin down the observable behaviour before refactoring.

They only use the outer layers (DotMage client, Api, Console), so they must
stay green through every refactoring step without modification.
"""

from __future__ import annotations

import io
import unittest
from pathlib import Path

from dotmage_lite import crypto
from dotmage_lite.api import Api
from dotmage_lite.client import DotMage
from dotmage_lite.db import InMemoryDB
from dotmage_lite.exceptions import (
    AppExistsError,
    AppOrEnvNotFoundError,
    BadRevisionError,
    DeviceRevokedError,
    DeviceScopeError,
    EnrollmentTokenRevokedError,
    InvalidBootstrapError,
    InvitationInvalidError,
    LastOwnerError,
    NotAnOwnerError,
    RevisionConflictError,
    RevisionNotFoundError,
    RoleForbiddenError,
    RotationIncompleteError,
    RotationInProgressError,
)


class VaultTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.api = Api(InMemoryDB())
        init = self.api.init_account("alice")
        self.bootstrap_secret = init["bootstrap_secret"]
        self.alice = DotMage(self.api, "alice-laptop")
        self.alice.bootstrap(self.bootstrap_secret, crypto.generate_account_key())
        self.alice.create_app("shop")
        self.alice.create_env("shop", "prod")
        self.alice.create_env("shop", "dev")

    def join(self, name: str, role: str) -> DotMage:
        invitation = self.alice.invite(name, role, "1d")
        member = DotMage(self.api, f"{name}-laptop")
        member.join(invitation["invitation_id"], invitation["redeem_secret"])
        return member

    def user_id(self, name: str) -> str:
        return next(u["id"] for u in self.alice.list_users()["users"] if u["name"] == name)


class AccountAndAppsTest(VaultTestCase):
    def test_bootstrap_with_wrong_secret_is_refused(self):
        with self.assertRaises(InvalidBootstrapError):
            DotMage(self.api, "x").bootstrap("wrong", crypto.generate_account_key())

    def test_apps_and_envs_are_listed_sorted(self):
        self.alice.create_app("api")
        apps = self.alice.list_apps()
        self.assertEqual([a["name"] for a in apps], ["api", "shop"])
        shop = apps[1]
        self.assertEqual([e["name"] for e in shop["environments"]], ["dev", "prod"])
        self.assertEqual(shop["environments"][0]["latest_rev"], 0)

    def test_duplicate_app_is_refused(self):
        with self.assertRaises(AppExistsError):
            self.alice.create_app("shop")

    def test_delete_app_cascades_to_envs_and_revisions(self):
        self.alice.set("shop", "prod", {"A": "1"})
        self.alice.delete_app("shop")
        self.assertEqual(self.alice.list_apps(), [])
        self.alice.create_app("shop")
        self.alice.create_env("shop", "prod")
        with self.assertRaises(RevisionNotFoundError):
            self.alice.pull("shop", "prod")


class RevisionsTest(VaultTestCase):
    def test_push_pull_roundtrip(self):
        result = self.alice.push("shop", "prod", "A=1\nB='two words'\n")
        self.assertEqual(result["rev_number"], 1)
        self.assertEqual(self.alice.pull("shop", "prod"), {"A": "1", "B": "two words"})
        self.assertEqual(self.alice.pull_text("shop", "prod", 1), 'A=1\nB="two words"\n')

    def test_server_stores_only_ciphertext(self):
        self.alice.push("shop", "prod", {"TOKEN": "very-secret"})
        stored = self.api.db.revisions
        self.assertTrue(stored)
        for revision in stored.values():
            self.assertNotIn("very-secret", revision.blob)

    def test_set_merges_with_latest_revision(self):
        self.alice.set("shop", "prod", {"A": "1", "B": "2"})
        self.alice.set("shop", "prod", {"B": "3", "C": "4"})
        self.assertEqual(self.alice.pull("shop", "prod"), {"A": "1", "B": "3", "C": "4"})
        self.alice.unset("shop", "prod", ["A"])
        self.assertEqual(self.alice.pull("shop", "prod"), {"B": "3", "C": "4"})

    def test_push_on_stale_parent_is_a_conflict(self):
        self.alice.push("shop", "prod", {"A": "1"})
        self.alice.push("shop", "prod", {"A": "2"})
        with self.assertRaises(RevisionConflictError) as ctx:
            self.alice.push("shop", "prod", {"A": "3"}, base_rev=1)
        self.assertEqual((ctx.exception.server_rev, ctx.exception.parent_rev), (2, 1))

    def test_get_revision_validates_rev(self):
        with self.assertRaises(RevisionNotFoundError):
            self.alice.pull("shop", "prod")
        self.alice.push("shop", "prod", {"A": "1"})
        with self.assertRaises(BadRevisionError):
            self.alice.pull("shop", "prod", "first")
        with self.assertRaises(RevisionNotFoundError):
            self.alice.pull("shop", "prod", 7)
        with self.assertRaises(AppOrEnvNotFoundError):
            self.alice.pull("shop", "stage")

    def test_history_is_newest_first_with_parents(self):
        self.alice.push("shop", "prod", {"A": "1"})
        self.alice.push("shop", "prod", {"A": "2"})
        history = self.alice.list_revisions("shop", "prod")
        self.assertEqual([r["rev_number"] for r in history], [2, 1])
        revision = self.api.get_revision(self.alice.device_token, "shop", "prod", "2")
        self.assertEqual(revision["parent_rev"], 1)
        first = self.api.get_revision(self.alice.device_token, "shop", "prod", "1")
        self.assertIsNone(first["parent_rev"])

    def test_rollback_copies_old_revision_on_top(self):
        self.alice.push("shop", "prod", {"A": "1"})
        self.alice.push("shop", "prod", {"A": "2"})
        result = self.alice.rollback("shop", "prod", 1)
        self.assertEqual(result, {"rev_number": 3, "copied_from": 1})
        self.assertEqual(self.alice.pull("shop", "prod"), {"A": "1"})
        top = self.alice.list_revisions("shop", "prod")[0]
        self.assertEqual(top["rollback_of"], 1)

    def test_diff_and_drift(self):
        self.alice.push("shop", "prod", {"A": "1", "B": "2"})
        self.alice.push("shop", "prod", {"A": "1", "B": "3", "C": "4"})
        diff = self.alice.diff("shop", "prod", 1)
        kinds = {c["key"]: c["kind"] for c in diff["changes"]}
        self.assertEqual(kinds, {"A": "unchanged", "B": "changed", "C": "added"})
        self.assertEqual(
            self.alice.status("shop", "prod", {"A": "1", "B": "3", "C": "4"})["state"], "synced"
        )
        self.assertEqual(self.alice.status("shop", "prod", {"A": "1"})["state"], "diverged")
        self.assertEqual(self.alice.status("shop", "dev", {"A": "1"})["state"], "no_remote")


class DevicesTest(VaultTestCase):
    def test_enroll_token_is_single_use(self):
        token = self.alice.gen_enroll_token("desktop", "1h")["token"]
        desktop = DotMage(self.api, "desktop")
        desktop.enroll(token, self.alice.account_key, self.alice.key_gen)
        self.alice.push("shop", "prod", {"A": "1"})
        self.assertEqual(desktop.pull("shop", "prod"), {"A": "1"})
        with self.assertRaises(EnrollmentTokenRevokedError):
            DotMage(self.api, "again").enroll(token, self.alice.account_key, 1)

    def test_ci_token_is_scoped_to_one_env(self):
        self.alice.push("shop", "prod", {"A": "1"})
        creds = self.alice.gen_ci_token("shop", "prod", "1d")
        ci = DotMage(self.api, "ci")
        ci.use_token(creds["device_token"])
        self.assertEqual(len(ci.list_revisions("shop", "prod")), 1)
        with self.assertRaises(DeviceScopeError):
            ci.list_revisions("shop", "dev")

    def test_revoked_device_is_locked_out(self):
        token = self.alice.gen_enroll_token("desktop", "1h")["token"]
        desktop = DotMage(self.api, "desktop")
        desktop.enroll(token, self.alice.account_key, 1)
        self.alice.revoke_device(desktop.device_id)
        with self.assertRaises(DeviceRevokedError):
            desktop.list_apps()
        listed = {d["id"]: d["revoked"] for d in self.alice.list_devices()}
        self.assertTrue(listed[desktop.device_id])


class TeamTest(VaultTestCase):
    def test_invited_member_can_read_secrets(self):
        self.alice.push("shop", "prod", {"A": "1"})
        bob = self.join("bob", "editor")
        self.assertEqual(bob.pull("shop", "prod"), {"A": "1"})
        bob.set("shop", "prod", {"B": "2"})
        self.assertEqual(self.alice.pull("shop", "prod"), {"A": "1", "B": "2"})

    def test_invitation_cannot_be_reused_or_forged(self):
        invitation = self.alice.invite("bob", "editor", "1d")
        with self.assertRaises(InvitationInvalidError):
            DotMage(self.api, "eve").join(invitation["invitation_id"], "guess")
        DotMage(self.api, "bob").join(invitation["invitation_id"], invitation["redeem_secret"])
        with self.assertRaises(InvitationInvalidError):
            DotMage(self.api, "bob2").join(invitation["invitation_id"], invitation["redeem_secret"])

    def test_roles(self):
        carol = self.join("carol", "viewer")
        with self.assertRaises(RoleForbiddenError):
            carol.create_app("blog")
        bob = self.join("bob", "editor")
        bob.create_app("blog")
        with self.assertRaises(NotAnOwnerError):
            bob.delete_app("blog")
        with self.assertRaises(NotAnOwnerError):
            bob.invite("dave")

    def test_last_owner_cannot_be_demoted_or_removed(self):
        alice_id = self.user_id("alice")
        with self.assertRaises(LastOwnerError):
            self.alice.change_role(alice_id, "editor")
        with self.assertRaises(LastOwnerError):
            self.alice.remove_user(alice_id)
        self.join("bob", "owner")
        self.assertEqual(self.alice.change_role(alice_id, "editor")["role"], "editor")

    def test_remove_user_revokes_all_their_devices(self):
        bob = self.join("bob", "editor")
        result = self.alice.remove_user(self.user_id("bob"))
        self.assertEqual(result["devices_revoked"], 1)
        self.assertTrue(result["rotation_required"])
        with self.assertRaises(DeviceRevokedError):
            bob.list_apps()
        statuses = {u["name"]: u["status"] for u in self.alice.list_users()["users"]}
        self.assertEqual(statuses, {"alice": "active", "bob": "removed"})


class RotationTest(VaultTestCase):
    def test_rotation_reencrypts_every_revision(self):
        self.alice.push("shop", "prod", {"A": "1"})
        self.alice.push("shop", "prod", {"A": "2"})
        self.alice.push("shop", "dev", {"D": "1"})
        old_blobs = {r.id: r.blob for r in self.api.db.revisions.values()}
        result = self.alice.rotate()
        self.assertEqual(result, {"current_key_gen": 2, "rewritten": 3})
        for revision in self.api.db.revisions.values():
            self.assertNotEqual(revision.blob, old_blobs[revision.id])
            self.assertEqual(revision.key_gen, 2)
        self.assertEqual(self.alice.pull("shop", "prod", 1), {"A": "1"})
        self.alice.push("shop", "prod", {"A": "3"})
        top = self.api.get_revision(self.alice.device_token, "shop", "prod", "last")
        self.assertEqual(top["key_gen"], 2)

    def test_writes_are_refused_during_rotation(self):
        self.alice.push("shop", "prod", {"A": "1"})
        self.api.rotate_begin(self.alice.device_token, 2)
        with self.assertRaises(RotationInProgressError):
            self.alice.push("shop", "prod", {"A": "2"})
        with self.assertRaises(RotationIncompleteError):
            self.api.rotate_complete(self.alice.device_token)
        with self.assertRaises(RotationInProgressError):
            self.alice.invite("bob")


class AuditTest(VaultTestCase):
    def test_audit_is_newest_first_and_filterable(self):
        bob = self.join("bob", "editor")
        bob.set("shop", "dev", {"A": "1"})
        events = self.alice.audit(limit=3)
        self.assertEqual([e["action"] for e in events], ["push", "user.joined", "user.invited"])
        self.assertEqual(events[0]["user"], "bob")
        dev_events = self.alice.audit(app="shop", env="dev")
        self.assertTrue(dev_events)
        self.assertTrue(all(e["env_name"] == "dev" for e in dev_events))


class ConsoleTest(unittest.TestCase):
    def test_demo_script_runs(self):
        from dotmage_lite.cli import Console

        script = Path(__file__).resolve().parent.parent / "demo" / "session.txt"
        out = io.StringIO()
        stdin = io.StringIO(script.read_text(encoding="utf-8"))
        stdin.isatty = lambda: False
        console = Console(stdin=stdin, stdout=out)
        console.api = Api(InMemoryDB())
        console.cmdloop()
        text = out.getvalue()
        self.assertIn("Conflict: server is at rev 3, you pushed on top of rev 2", text)
        self.assertIn("This device token is scoped to another app/env", text)
        self.assertIn("Viewers are read-only", text)
        self.assertIn("Cannot demote or remove the last active owner", text)
        self.assertIn("key rotated to gen 2, 4 blob(s) re-encrypted", text)
        self.assertNotIn("Traceback", text)


if __name__ == "__main__":
    unittest.main()
