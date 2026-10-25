"""Time-dependent behaviour, driven through the injected clock.

Before the clock became an explicit dependency of `Api`, every service read
`datetime.now()` itself and none of these scenarios could be tested without
monkey-patching the standard library.
"""

from __future__ import annotations

import itertools
import unittest
from datetime import datetime, timedelta, timezone

from dotmage_lite import crypto
from dotmage_lite.api import Api
from dotmage_lite.client import DotMage
from dotmage_lite.db import InMemoryDB
from dotmage_lite.exceptions import (
    EnrollmentTokenExpiredError,
    InvitationInvalidError,
    TokenExpiredError,
)
from dotmage_lite.settings import Settings
from dotmage_lite.tokens import TokenGenerator, sha256_hash


class FakeClock:
    def __init__(self) -> None:
        self.now = datetime(2026, 10, 26, 12, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, **delta) -> None:
        self.now += timedelta(**delta)


def counting_tokens() -> TokenGenerator:
    counter = itertools.count(1)

    def make(prefix: str):
        def generate() -> tuple[str, str]:
            raw = f"{prefix}-{next(counter)}"
            return raw, sha256_hash(raw)
        return generate

    return TokenGenerator(
        device=make("dtok"), refresh=make("rtok"), enrollment=make("etok"),
        bootstrap=lambda: "bootstrap",
    )


class TimeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock()
        self.api = Api(
            InMemoryDB(), clock=self.clock, tokens=counting_tokens(),
            settings=Settings(token_ttl_seconds=3600),
        )
        secret = self.api.init_account("alice")["bootstrap_secret"]
        self.alice = DotMage(self.api, "alice-laptop")
        self.alice.bootstrap(secret, crypto.generate_account_key())

    def test_tokens_are_deterministic_when_injected(self):
        self.assertEqual(self.alice.device_token, "dtok-1")
        self.assertEqual(self.alice.gen_enroll_token("x", "1h")["token"], "etok-3")

    def test_timestamps_come_from_the_clock(self):
        self.alice.create_app("shop")
        self.assertEqual(self.alice.list_apps()[0]["created_at"], "2026-10-26T12:00:00+00:00Z")
        self.assertEqual(self.alice.audit(limit=1)[0]["at"], "2026-10-26T12:00:00+00:00Z")

    def test_device_token_expires_after_ttl(self):
        self.clock.advance(minutes=59)
        self.alice.list_apps()
        self.clock.advance(minutes=2)
        with self.assertRaises(TokenExpiredError):
            self.alice.list_apps()

    def test_enrollment_token_expires(self):
        token = self.alice.gen_enroll_token("desktop", "10m")["token"]
        self.clock.advance(minutes=11)
        with self.assertRaises(EnrollmentTokenExpiredError):
            DotMage(self.api, "desktop").enroll(token, self.alice.account_key, 1)

    def test_invitation_expires(self):
        invitation = self.alice.invite("bob", "editor", "30m", redeem_secret="s")
        self.clock.advance(minutes=31)
        listed = self.alice.list_users()["invitations"]
        self.assertEqual(listed[0]["status"], "expired")
        with self.assertRaises(InvitationInvalidError):
            DotMage(self.api, "bob").join(invitation["invitation_id"], "s")

    def test_abandoned_redeem_self_heals_after_grace(self):
        invitation = self.alice.invite("bob", "editor", "7d", redeem_secret="s")
        self.api.redeem(invitation["invitation_id"], "s")
        self.clock.advance(minutes=16)
        with self.assertRaises(InvitationInvalidError):
            self.api.complete_invitation(invitation["invitation_id"], "s", "bob-laptop")


if __name__ == "__main__":
    unittest.main()
