import unittest
import time
import threading
from unittest.mock import patch

import httpx

from app.main import app
from app.services.duplicates import Drug, Ingredient
from app.services.dur_api_check import DURMappingUnavailable
from app.services.ingredient_data import fetch_selected_drugs


class CompareDisplayTest(unittest.IsolatedAsyncioTestCase):
    async def test_both_checks_use_same_incomplete_ingredient_data(self):
        drugs = {
            "1": Drug("1", "첫 약", (Ingredient("A", "성분 A"),)),
            "2": Drug("2", "둘째 약", (Ingredient("B", "성분 B"),), False),
        }
        metadata = {"sample": False, "issues": [{"item_seq": "2", "message": "성분 일부 미확인"}]}
        mapping = {"rules": [{"left_m_codes": ["A"], "right_m_codes": ["B"],
                              "left_dur_code": "DA", "right_dur_code": "DB",
                              "left_name": "성분 A", "right_name": "성분 B"}],
                   "compound_rules": [], "skipped_rows": [], "mapping_complete": True}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            with (patch("app.features.compare.fetch_selected_drugs", return_value=(drugs, metadata)) as fetch,
                  patch("app.features.compare.load_dur_mapping", return_value=mapping)):
                response = await client.post("/compare/check", data={"item_seq": ["1", "2"]})
        fetch.assert_called_once()
        self.assertIn("전체 성분을 확인하지 못했어요", response.json()["duplicates"])
        self.assertIn("성분 A", response.json()["dur"])
        self.assertIn("성분 일부 미확인", response.json()["dur"])

    async def test_shared_lookup_and_unavailable_dur_keeps_duplicate_result(self):
        drugs = {
            "1": Drug("1", "첫 약", (Ingredient("A", "공통 성분"),)),
            "2": Drug("2", "둘째 약", (Ingredient("A", "공통 성분"),)),
        }
        metadata = {"sample": False, "issues": []}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            with (patch("app.features.compare.fetch_selected_drugs", return_value=(drugs, metadata)) as fetch,
                  patch("app.features.compare.load_dur_mapping", side_effect=DURMappingUnavailable("자료 없음"))):
                response = await client.post("/compare/check", data={"item_seq": ["1", "2"]})
        self.assertEqual(response.status_code, 200)
        fetch.assert_called_once()
        self.assertIn("공통 성분", response.json()["duplicates"])
        self.assertIn("자료 없음", response.json()["dur"])
        self.assertIn("모두 확인하지 못했어요", response.json()["dur"])

    async def test_invalid_selection_is_rejected_before_fetch(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            with patch("app.features.compare.fetch_selected_drugs") as fetch:
                response = await client.post("/compare/check", data={"item_seq": ["1"]})
        self.assertEqual(response.status_code, 400)
        fetch.assert_not_called()

    async def test_dur_fragment_shows_condition_and_dosage_limits(self):
        result = {
            "relations": [{"ingredient_names": ["A", "B"], "drug_pairs": [],
                           "reason": "사유", "conditions": "조건",
                           "condition_scope": "환자별 조건 미판정"}],
            "complete": True, "issues": [], "dosage_limitations": ["용량 미판정"],
        }
        drugs = {"1": Drug("1", "첫 약", (Ingredient("A", "A"),)), "2": Drug("2", "둘째 약", (Ingredient("B", "B"),))}
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            with (patch("app.features.compare.fetch_selected_drugs", return_value=(drugs, {"sample": False, "issues": []})),
                  patch("app.features.compare.load_dur_mapping", return_value={}),
                  patch("app.features.compare.evaluate_api_mapping", return_value=result)):
                response = await client.post("/compare/check", data={"item_seq": ["1", "2"]})
        self.assertEqual(response.status_code, 200)
        self.assertIn("환자별 조건 미판정", response.json()["dur"])
        self.assertIn("용량 미판정", response.json()["dur"])


class IngredientDeadlineTest(unittest.TestCase):
    def test_slow_item_is_unverified_and_fast_item_is_kept(self):
        release = threading.Event()

        def fetch(seq, deadline):
            if seq == "2":
                release.wait(2)
            return Drug(seq, f"약 {seq}", (Ingredient("A", "성분"),)), None

        try:
            with patch.dict("os.environ", {"MFDS_API_KEY": "test"}), patch(
                "app.services.ingredient_data._fetch_drug", side_effect=fetch
            ):
                start = time.monotonic()
                drugs, metadata = fetch_selected_drugs(["1", "2"], timeout_seconds=0.1)
                self.assertLess(time.monotonic() - start, 1)
                self.assertTrue(drugs["1"].complete)
                self.assertFalse(drugs["2"].complete)
                self.assertEqual(metadata["issues"][0]["kind"], "timeout")
        finally:
            release.set()
