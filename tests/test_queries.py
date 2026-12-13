"""Characterization tests for the code rebuilt from functional tools: `.env` parsing,
stale revisions of a key rotation and the audit feed. Outer layers only."""

from __future__ import annotations

import unittest

from dotmage_lite import crypto, dotenv
from dotmage_lite.bootstrap import create_api
from dotmage_lite.client import DotMage


class ParseTest(unittest.TestCase):
    def test_empty_text(self) -> None:
        self.assertEqual(dotenv.parse(""), {})
        self.assertEqual(dotenv.parse("\n  \n"), {})

    def test_comments_blank_lines_and_export_are_skipped(self) -> None:
        text = "# comment\n\nexport A=1\n  B = two  \n#C=3\n"
        self.assertEqual(dotenv.parse(text), {"A": "1", "B": "two"})

    def test_lines_without_a_key_or_an_equals_sign_are_dropped(self) -> None:
        self.assertEqual(dotenv.parse("JUST_KEY\n=1\nexport\nC=\n"), {"C": ""})

    def test_quotes_are_removed(self) -> None:
        text = "D='x y'\nE=\"a\\nb\"\nF='unclosed\n"
        self.assertEqual(dotenv.parse(text), {"D": "x y", "E": "a\nb", "F": "'unclosed"})

    def test_last_assignment_wins_and_value_may_contain_equals(self) -> None:
        self.assertEqual(dotenv.parse("A=1\nB=2\nA=b=c\n"), {"A": "b=c", "B": "2"})
        self.assertEqual(list(dotenv.parse("B=1\nA=2\nB=3\n")), ["B", "A"])

    def test_export_must_be_a_separate_word(self) -> None:
        self.assertEqual(dotenv.parse("exportA=1\nexport   B=2\n"), {"exportA": "1", "B": "2"})


class VaultTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.api = create_api()
        secret = self.api.init_account("alice")["bootstrap_secret"]
        self.alice = DotMage(self.api, "alice-laptop")
        self.alice.bootstrap(secret, crypto.generate_account_key())
        self.token = self.alice.device_token


class StaleRevisionsTest(VaultTestCase):
    def setUp(self) -> None:
        super().setUp()
        for app in ("web", "api"):
            self.alice.create_app(app)
            for env in ("prod", "dev"):
                self.alice.create_env(app, env)
        self.alice.push("web", "prod", {"A": "1"})
        self.alice.push("web", "dev", {"A": "1"})
        self.alice.push("api", "prod", {"A": "1"})
        self.alice.push("api", "prod", {"A": "2"})

    def stale(self) -> list[tuple[str, str, int]]:
        status = self.api.rotate_status(self.token)
        return [(item["app"], item["env"], item["rev_number"]) for item in status["stale"]]

    def test_stale_revisions_are_ordered_by_app_env_and_number(self) -> None:
        self.api.rotate_begin(self.token, 2)
        expected = [("api", "prod", 1), ("api", "prod", 2), ("web", "dev", 1), ("web", "prod", 1)]
        self.assertEqual(self.stale(), expected)
        self.assertEqual(self.api.rotate_status(self.token)["stale_count"], 4)

    def test_rewritten_revision_is_no_longer_stale(self) -> None:
        self.api.rotate_begin(self.token, 2)
        self.api.rotate_put_blob(self.token, "api", "prod", 1, blob="new", key_gen=2)
        self.assertNotIn(("api", "prod", 1), self.stale())
        self.assertEqual(len(self.stale()), 3)

    def test_stale_items_carry_the_blob_and_its_key_generation(self) -> None:
        self.api.rotate_begin(self.token, 2)
        item = self.api.rotate_status(self.token)["stale"][0]
        self.assertEqual(item["key_gen"], 1)
        self.assertEqual(crypto.decrypt_blob(self.alice.account_key, item["blob"]), {"A": "1"})


class AuditFeedTest(VaultTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.alice.create_app("shop")
        self.alice.create_env("shop", "prod")
        self.alice.create_env("shop", "dev")
        invitation = self.alice.invite("bob", "editor", "1d")
        self.bob = DotMage(self.api, "bob-laptop")
        self.bob.join(invitation["invitation_id"], invitation["redeem_secret"])
        self.bob.push("shop", "dev", {"A": "1"})
        self.alice.push("shop", "prod", {"A": "1"})

    def test_authors_are_named_and_limit_keeps_the_newest(self) -> None:
        events = self.alice.audit(limit=2)
        self.assertEqual(
            [(e["action"], e["user"]) for e in events], [("push", "alice"), ("push", "bob")]
        )

    def test_filters_by_app_and_env(self) -> None:
        events = self.alice.audit(app="shop", env="dev")
        self.assertEqual(
            [(e["action"], e["env_name"]) for e in events],
            [("push", "dev"), ("env.created", "dev")],
        )

    def test_whole_feed_is_newest_first(self) -> None:
        actions = [e["action"] for e in self.alice.audit()]
        self.assertEqual(actions[0], "push")
        self.assertEqual(actions[-1], "account.init")
        self.assertEqual(self.alice.audit(limit=100)[-1]["user"], "alice")


if __name__ == "__main__":
    unittest.main()
