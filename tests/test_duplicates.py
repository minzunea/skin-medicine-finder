import itertools
import os
import unittest
from unittest.mock import patch

from app.services.duplicates import Drug, Ingredient, compare_ingredients
from app.services.ingredient_data import (
    IngredientSourceError,
    SAMPLE_DRUGS,
    fetch_selected_drugs,
)

TYLENOL = "202106092"
PANKOL = "196800036"
FUCIDIN = "197900171"


class DuplicateTests(unittest.TestCase):
    def test_compound_and_order(self):
        expected = compare_ingredients([TYLENOL, PANKOL, FUCIDIN], SAMPLE_DRUGS)
        self.assertEqual([d["code"] for d in expected["duplicates"]], ["M040353"])
        self.assertTrue(expected["duplicates_complete"])
        for order in itertools.permutations([TYLENOL, PANKOL, FUCIDIN]):
            self.assertEqual(compare_ingredients(list(order), SAMPLE_DRUGS), expected)

    def test_incomplete_preserves_known_duplicate(self):
        drugs = dict(SAMPLE_DRUGS)
        drugs["UNKNOWN"] = Drug("UNKNOWN", "UNKNOWN", (), False)
        result = compare_ingredients([TYLENOL, PANKOL, "UNKNOWN"], drugs)
        self.assertFalse(result["duplicates_complete"])
        self.assertEqual(len(result["duplicates"]), 1)
        self.assertEqual(result["unverified_items"], [{"item_seq": "UNKNOWN", "name": "UNKNOWN"}])

    def test_no_overlap(self):
        result = compare_ingredients([TYLENOL, FUCIDIN], SAMPLE_DRUGS)
        self.assertEqual(result["duplicates"], [])
        self.assertTrue(result["duplicates_complete"])

    def test_codes_not_names_and_no_self_duplicate(self):
        drugs = {
            "A": Drug("A", "A", (Ingredient("1", "same"), Ingredient("1", "same"))),
            "B": Drug("B", "B", (Ingredient("2", "same"),)),
        }
        self.assertEqual(compare_ingredients(["A", "B"], drugs)["duplicates"], [])

    def test_invalid_count(self):
        for selected in ([], [TYLENOL], [TYLENOL, TYLENOL], list("abcdef")):
            with self.assertRaises(ValueError):
                compare_ingredients(selected, SAMPLE_DRUGS)

    def test_partial_compound(self):
        drugs = dict(SAMPLE_DRUGS)
        drugs["PARTIAL"] = Drug(
            "PARTIAL",
            "partial",
            (Ingredient("M040353", "known"), Ingredient("", "unknown")),
        )
        result = compare_ingredients([TYLENOL, "PARTIAL"], drugs)
        self.assertFalse(result["duplicates_complete"])
        self.assertEqual(len(result["duplicates"]), 1)


class IngredientSourceTests(unittest.TestCase):
    def test_sample_uses_search_pr_item_codes(self):
        with patch.dict(os.environ, {"MFDS_API_KEY": ""}):
            drugs, metadata = fetch_selected_drugs([TYLENOL, PANKOL, "UNKNOWN"])
        self.assertTrue(metadata["sample"])
        self.assertEqual(drugs[TYLENOL].name, "타이레놀정500밀리그람(아세트아미노펜)")
        self.assertFalse(drugs["UNKNOWN"].complete)
        self.assertEqual(metadata["issues"][0]["kind"], "sample_missing")

    def test_live_lookup_fetches_only_selected_items(self):
        detail = {
            "ITEM_SEQ": TYLENOL,
            "ITEM_NAME": "타이레놀정500밀리그람(아세트아미노펜)",
            "MATERIAL_NAME": "성분명 : 아세트아미노펜|분량 : 500",
        }
        ingredients = [{
            "ITEM_SEQ": TYLENOL,
            "MTRAL_CODE": "M040353",
            "MTRAL_NM": "아세트아미노펜",
        }]
        with patch.dict(os.environ, {"MFDS_API_KEY": "test-key"}):
            with patch(
                "app.services.ingredient_data._request_items",
                side_effect=[[detail], ingredients],
            ) as request:
                drugs, metadata = fetch_selected_drugs([TYLENOL])
        self.assertFalse(metadata["sample"])
        self.assertEqual(metadata["issues"], [])
        self.assertTrue(drugs[TYLENOL].complete)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args_list[0].args[2], TYLENOL)
        self.assertEqual(request.call_args_list[1].args[2], TYLENOL)

    def test_incomplete_and_source_failure_are_distinct(self):
        detail = {
            "ITEM_SEQ": TYLENOL,
            "ITEM_NAME": "타이레놀",
            "MATERIAL_NAME": "성분명 : 아세트아미노펜|성분명 : 빠진성분",
        }
        one_ingredient = [{
            "ITEM_SEQ": TYLENOL,
            "MTRAL_CODE": "M040353",
            "MTRAL_NM": "아세트아미노펜",
        }]
        with patch.dict(os.environ, {"MFDS_API_KEY": "test-key"}):
            with patch(
                "app.services.ingredient_data._request_items",
                side_effect=[[detail], one_ingredient, IngredientSourceError("down")],
            ):
                drugs, metadata = fetch_selected_drugs([TYLENOL, PANKOL])
        self.assertFalse(drugs[TYLENOL].complete)
        self.assertFalse(drugs[PANKOL].complete)
        self.assertEqual([issue["kind"] for issue in metadata["issues"]], ["incomplete", "source_error"])


if __name__ == "__main__":
    unittest.main()
