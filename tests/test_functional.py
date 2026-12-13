"""General-purpose functional tools."""

from __future__ import annotations

import unittest
from operator import itemgetter

from dotmage_lite.functional import index_by


class IndexByTest(unittest.TestCase):
    def test_items_are_looked_up_by_their_key(self) -> None:
        people = ({"id": 1, "name": "alice"}, {"id": 2, "name": "bob"})
        self.assertEqual(index_by(people, itemgetter("id")), {1: people[0], 2: people[1]})

    def test_last_item_wins_on_equal_keys(self) -> None:
        self.assertEqual(index_by(["ab", "ac", "b"], itemgetter(0)), {"a": "ac", "b": "b"})

    def test_empty_input_and_any_iterable(self) -> None:
        self.assertEqual(index_by([], len), {})
        self.assertEqual(index_by(iter(["x", "yy"]), len), {1: "x", 2: "yy"})

    def test_input_is_left_untouched(self) -> None:
        words = ("b", "a")
        index_by(words, str.upper)
        self.assertEqual(words, ("b", "a"))


if __name__ == "__main__":
    unittest.main()
