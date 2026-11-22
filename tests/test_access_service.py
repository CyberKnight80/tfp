"""Request authorization is one call: who makes the request and when."""

from __future__ import annotations

import unittest
from datetime import datetime, timezone

from dotmage_lite import crypto
from dotmage_lite.api import Api
from dotmage_lite.client import DotMage
from dotmage_lite.db import InMemoryDB
from dotmage_lite.exceptions import (
    DeviceScopeError,
    InvalidTokenError,
    NotAuthenticatedError,
    RoleForbiddenError,
)

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


class AccessServiceTest(unittest.TestCase):
    def setUp(self) -> None:
        self.api = Api(InMemoryDB(), clock=lambda: NOW)
        secret = self.api.init_account("alice")["bootstrap_secret"]
        self.alice = DotMage(self.api, "alice")
        self.alice.bootstrap(secret, crypto.generate_account_key())
        self.token = self.alice.device_token

    def test_valid_token_gives_actor_and_request_time(self) -> None:
        actor, now = self.api.services.access.authorize(self.token)
        self.assertEqual(now, NOW)
        self.assertIsNotNone(actor.device_id)

    def test_missing_token_is_not_authenticated(self) -> None:
        with self.assertRaises(NotAuthenticatedError):
            self.api.services.access.authorize(None)

    def test_unknown_token_is_invalid(self) -> None:
        with self.assertRaises(InvalidTokenError):
            self.api.services.access.authorize("nope")

    def test_owner_passes_every_role(self) -> None:
        self.api.services.access.authorize(self.token, role="owner")

    def test_viewer_cannot_act_as_editor(self) -> None:
        invitation = self.alice.invite("bob", "viewer", "1d")
        bob = DotMage(self.api, "bob")
        bob.join(invitation["invitation_id"], invitation["redeem_secret"])
        with self.assertRaises(RoleForbiddenError):
            self.api.services.access.authorize(bob.device_token, role="editor")

    def test_ci_token_is_limited_to_its_scope(self) -> None:
        self.api.create_app(self.token, "web")
        self.api.create_env(self.token, "web", "prod")
        ci = self.api.ci_token(self.token, "web", "prod", "1h")["device_token"]
        self.api.services.access.authorize(ci, scope=("web", "prod"))
        with self.assertRaises(DeviceScopeError):
            self.api.services.access.authorize(ci, scope=("web", "dev"))


if __name__ == "__main__":
    unittest.main()
