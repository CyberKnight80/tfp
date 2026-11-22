"""Session is the only place of the client that touches crypto."""

from __future__ import annotations

import unittest

from dotmage_lite.client import LockedError, Session
from dotmage_lite.crypto import ContentIntegrityError, content_hash
from dotmage_lite.tokens import sha256_hash

ENV = {"A": "1", "B": "two"}


class SessionTest(unittest.TestCase):
    def test_generated_sessions_have_different_keys(self) -> None:
        self.assertNotEqual(Session.generate().account_key, Session.generate().account_key)

    def test_open_decrypts_and_checks_the_hash(self) -> None:
        session = Session.generate()
        blob, digest = session.encrypt(ENV)
        self.assertEqual(session.open(blob, digest), ENV)

    def test_open_rejects_a_wrong_hash(self) -> None:
        session = Session.generate()
        blob, _ = session.encrypt(ENV)
        with self.assertRaises(ContentIntegrityError):
            session.open(blob, content_hash({"A": "other"}))

    def test_invitation_can_be_opened_with_the_secret_only(self) -> None:
        session = Session.generate(key_gen=3)
        redeem_hash, sealed = session.invitation("s3cret")
        self.assertEqual(redeem_hash, sha256_hash("s3cret"))
        invitee = Session.from_invitation(sealed, "s3cret", 3)
        self.assertEqual(invitee, session)

    def test_locked_session_has_no_key(self) -> None:
        with self.assertRaises(LockedError):
            Session().account_key


if __name__ == "__main__":
    unittest.main()
