import unittest
from unittest.mock import patch

import httpx

from app.main import app


class CompareDisplayTest(unittest.IsolatedAsyncioTestCase):
    async def test_dur_fragment_shows_condition_and_dosage_limits(self):
        result = {
            "relations": [{"ingredient_names": ["A", "B"], "drug_pairs": [],
                           "reason": "사유", "conditions": "조건",
                           "condition_scope": "환자별 조건 미판정"}],
            "complete": True, "issues": [], "dosage_limitations": ["용량 미판정"],
        }
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            with patch("app.features.contraindications.check_selected_with_api", return_value=result):
                response = await client.post("/compare/contraindications", data={"item_seq": ["1", "2"], "fragment": "1"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("환자별 조건 미판정", response.text)
        self.assertIn("용량 미판정", response.text)
