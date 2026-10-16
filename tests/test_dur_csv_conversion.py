"""변환기 불완전성 플래그 및 실제 CSV 사례 회귀 테스트."""
import json
import tempfile
import unittest
from pathlib import Path

from scripts.build_dur_snapshot import build, read_rows


class DURConversionTest(unittest.TestCase):
    def test_observed_product_and_pair_not_overclaimed(self):
        rows = [{
            "TYPE_NAME": "병용금기", "ITEM_SEQ": "200806769",
            "ITEM_NAME": "네오티가손캡슐10밀리그램(아시트레틴)",
            "INGR_CODE": "D000019", "INGR_KOR_NAME": "아시트레틴",
            "MIX_INGR": "", "MIXTURE_INGR_CODE": "D000127",
            "MIXTURE_INGR_KOR_NAME": "미노사이클린",
            "NOTIFICATION_DATE": "20070411", "REMARK": ""
        }]
        snapshot, stats = build(rows)
        self.assertFalse(snapshot["mapping_complete"])
        self.assertEqual(snapshot["covered_codes"], [])
        self.assertEqual(stats["distinct_pairs"], 1)
        prod = snapshot["products"]["200806769"]
        self.assertFalse(prod["ingredients_complete"])
        self.assertEqual([i["code"] for i in prod["ingredients"]], ["D000019"])
        self.assertIsNone(prod["ingredients"][0]["amount"])
        self.assertEqual(snapshot["rules"][0]["right_code"], "D000127")

    def test_duplicate_direction_deduped(self):
        def row(seq, a, b):
            return {"TYPE_NAME": "병용금기", "ITEM_SEQ": seq,
                    "ITEM_NAME": seq, "INGR_CODE": a, "INGR_KOR_NAME": a,
                    "MIX_INGR": "", "MIXTURE_INGR_CODE": b,
                    "MIXTURE_INGR_KOR_NAME": b, "NOTIFICATION_DATE": "20200101", "REMARK": ""}
        snap, counts = build([row('1','D000019','D000127'), row('2','D000127','D000019')])
        self.assertEqual(len(snap["rules"]), 1)


if __name__ == "__main__":
    unittest.main()
