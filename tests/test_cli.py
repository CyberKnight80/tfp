"""The console is built by the composition root and drives the system end to end."""

from __future__ import annotations

import io
import unittest

from dotmage_lite.bootstrap import create_api
from dotmage_lite.cli import Console


def run(script: str) -> str:
    out = io.StringIO()
    Console(stdin=io.StringIO(script), stdout=out).cmdloop()
    return out.getvalue()


class ConsoleTest(unittest.TestCase):
    def test_init_creates_a_vault_and_enrolls_the_first_device(self) -> None:
        output = run("init alice\nquit\n")
        self.assertIn("vault created, owner 'alice'", output)
        self.assertIn("alice-laptop", output)

    def test_secrets_round_trip_through_the_console(self) -> None:
        output = run(
            "init alice\napp create shop\nenv create shop dev\nset shop dev A=1\npull shop dev\nquit\n"
        )
        self.assertIn("A=1", output)

    def test_domain_errors_are_reported_not_raised(self) -> None:
        self.assertIn("error:", run("app list\nquit\n"))

    def test_create_api_gives_independent_storage(self) -> None:
        self.assertIsNot(create_api().db, create_api().db)


if __name__ == "__main__":
    unittest.main()
