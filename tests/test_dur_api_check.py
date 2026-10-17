
"""공식 DUR API 기반 병용금기 검사 경로의 회귀 테스트."""

import unittest
from unittest.mock import patch

from app.services.duplicates import Drug, Ingredient
from app.services.dur_api_check import check_selected_with_api


class DURAPICheckTests(unittest.TestCase):

    def setUp(self):
        # 테스트 전용 고정 DUR 규칙
        self.mapping = {
            "source": "DUR test fixture",
            "retrieved_at": "2026-10-16T00:00:00+00:00",
            "source_total_count": 3,
            "mapping_complete": False,
            "m_to_d": {
                "M083734": ["D000762"],
                "M089710": ["D000027"],
            },
            "rules": [
                {
                    "left_dur_code": "D000762",
                    "right_dur_code": "D000027",
                    "left_m_codes": ["M083734"],
                    "right_m_codes": ["M089710"],
                    "left_name": "이트라코나졸",
                    "right_name": "심바스타틴",
                    "reason": "횡문근융해증",
                    "conditions": "",
                    "notification_date": "20090303",
                    "source": "DUR test fixture",
                }
            ],
            "compound_rules": [
                {"row": 1, "reason": "복합 조건 테스트"}
            ],
            "skipped_rows": [
                {
                    "row": 2,
                    "reason": "DUR 코드 또는 M 원료코드 미확인",
                }
            ],
        }

        self.drugs = {
            "199806500": Drug(
                "199806500",
                "스포라녹스액(이트라코나졸)",
                (Ingredient("M083734", "이트라코나졸"),),
                True,
            ),
            "200200173": Drug(
                "200200173",
                "심바로드정20밀리그램(심바스타틴)",
                (Ingredient("M089710", "심바스타틴"),),
                True,
            ),
        }

    def run_check(self, selected, drugs, metadata=None):
        if metadata is None:
            metadata = {
                "sample": False,
                "issues": [],
            }

        with (
            patch(
                "app.services.dur_api_check.load_dur_mapping",
                return_value=self.mapping,
            ),
            patch(
                "app.services.dur_api_check.fetch_selected_drugs",
                return_value=(drugs, metadata),
            ),
        ):
            return check_selected_with_api(selected)

    def test_known_contraindication_is_found(self):
        """실제 라우터 사용 경로에서 양성 관계가 발견된다."""

        result = self.run_check(
            ["199806500", "200200173"],
            self.drugs,
        )

        self.assertTrue(result["found"])
        self.assertFalse(result["complete"])
        self.assertEqual(result["status"], "found")
        self.assertEqual(len(result["relations"]), 1)

        relation = result["relations"][0]

        self.assertEqual(
            set(relation["codes"]),
            {"D000762", "D000027"},
        )
        self.assertEqual(relation["reason"], "횡문근융해증")
        self.assertEqual(len(relation["drug_pairs"]), 1)

    def test_missing_data_is_not_reported_as_safe(self):
        """자료 미확인 상태에서 금기 없음으로 확정하지 않는다."""

        selected = ["199806500", "UNKNOWN"]

        result = self.run_check(
            selected,
            {"199806500": self.drugs["199806500"]},
            {
                "sample": False,
                "issues": [
                    {
                        "item_seq": "UNKNOWN",
                        "message": "성분 조회 실패",
                    }
                ],
            },
        )

        self.assertFalse(result["found"])
        self.assertFalse(result["complete"])
        self.assertEqual(result["status"], "unverified")
        self.assertEqual(result["relations"], [])

        issues = "\n".join(result["issues"])

        self.assertIn("UNKNOWN", issues)
        self.assertIn("복합 조건", issues)
        self.assertIn("매핑", issues)


if __name__ == "__main__":
    unittest.main()
