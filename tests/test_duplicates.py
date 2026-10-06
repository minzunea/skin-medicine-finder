import itertools
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.services.duplicates import Drug, Ingredient, compare_ingredients
from app.services.ingredient_data import SAMPLE_DRUGS, load_drugs


class DuplicateTests(unittest.TestCase):
    def test_compound_and_order(self):
        expected = compare_ingredients(["SAMPLE-A", "SAMPLE-B", "SAMPLE-C"], SAMPLE_DRUGS)
        self.assertEqual([d["code"] for d in expected["duplicates"]], ["SAMPLE-001"])
        self.assertTrue(expected["duplicates_complete"])
        for order in itertools.permutations(["SAMPLE-A", "SAMPLE-B", "SAMPLE-C"]):
            self.assertEqual(compare_ingredients(list(order), SAMPLE_DRUGS), expected)

    def test_incomplete_preserves_known_duplicate(self):
        result = compare_ingredients(["SAMPLE-A", "SAMPLE-B", "SAMPLE-D", "UNKNOWN"], SAMPLE_DRUGS)
        self.assertFalse(result["duplicates_complete"])
        self.assertEqual(len(result["duplicates"]), 1)
        self.assertEqual({d["item_seq"] for d in result["unverified_items"]}, {"SAMPLE-D", "UNKNOWN"})

    def test_no_overlap(self):
        result = compare_ingredients(["SAMPLE-A", "SAMPLE-C"], SAMPLE_DRUGS)
        self.assertEqual(result["duplicates"], [])
        self.assertTrue(result["duplicates_complete"])

    def test_codes_not_names_and_no_self_duplicate(self):
        drugs = {
            "A": Drug("A", "A", (Ingredient("1", "same"), Ingredient("1", "same"))),
            "B": Drug("B", "B", (Ingredient("2", "same"),)),
        }
        self.assertEqual(compare_ingredients(["A", "B"], drugs)["duplicates"], [])

    def test_invalid_count(self):
        for selected in ([], ["SAMPLE-A"], ["SAMPLE-A", "SAMPLE-A"], list("abcdef")):
            with self.assertRaises(ValueError):
                compare_ingredients(selected, SAMPLE_DRUGS)

    def test_partial_compound(self):
        drugs = dict(SAMPLE_DRUGS)
        drugs["PARTIAL"] = Drug("PARTIAL", "partial", (Ingredient("SAMPLE-001", "known"), Ingredient("", "unknown")))
        result = compare_ingredients(["SAMPLE-A", "PARTIAL"], drugs)
        self.assertFalse(result["duplicates_complete"])
        self.assertEqual(len(result["duplicates"]), 1)

    def test_sqlite_source_and_missing_db(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "ingredients.db"
            with sqlite3.connect(path) as conn:
                conn.executescript(Path("scripts/ingredient_schema.sql").read_text())
                conn.executemany("INSERT INTO ingredient_drugs VALUES (?, ?, ?)", [("A", "A", 1), ("B", "B", 0)])
                conn.execute("INSERT INTO active_ingredients VALUES ('A', '001', 'active')")
                conn.execute("INSERT INTO ingredient_metadata VALUES (1, 'test source', '2026-10-07')")
            with patch.dict(os.environ, {"INGREDIENT_DB_PATH": str(path)}):
                drugs, metadata = load_drugs()
                self.assertFalse(metadata["sample"])
                self.assertEqual(metadata["source"], "test source")
                self.assertFalse(compare_ingredients(["A", "B"], drugs)["duplicates_complete"])
            missing = Path(directory) / "missing.db"
            with patch.dict(os.environ, {"INGREDIENT_DB_PATH": str(missing)}):
                with self.assertRaises(sqlite3.Error):
                    load_drugs()
                self.assertFalse(missing.exists())
