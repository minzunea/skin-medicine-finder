"""복합 DUR 규칙 원천 변환 회귀 테스트."""

import unittest

from app.services.dur_mapping import build_mapping


class DURMappingTests(unittest.TestCase):
    def test_compound_source_fields_are_preserved(self):
        raw = {
            "source": "DUR fixture",
            "retrieved_at": "2026-11-11T00:00:00+00:00",
            "total_count": 1,
            "items": [{
                "TYPE_NAME": "병용금기",
                "DEL_YN": "정상",
                "INGR_CODE": "D_BASE",
                "MIXTURE_INGR_CODE": "D_TARGET",
                "ORI": "[M_BASE][M_MIX]",
                "MIXTURE_ORI": "[M_TARGET]",
                "MIX_TYPE": "복합",
                "MIXTURE_MIX_TYPE": "단일",
                "INGR_KOR_NAME": "기본 성분",
                "MIXTURE_INGR_KOR_NAME": "상대 성분",
                "PROHBT_CONTENT": "테스트 사유",
                "REMARK": "테스트 조건",
                "NOTIFICATION_DATE": "20260101",
                "MIX": "[D_MIX]추가 구성성분",
                "MIXTURE_MIX": "",
            }],
        }

        result = build_mapping(raw)

        self.assertEqual(result["rules"], [])
        self.assertEqual(len(result["compound_rules"]), 1)
        rule = result["compound_rules"][0]

        self.assertEqual(rule["left_mix_type"], "복합")
        self.assertEqual(rule["right_mix_type"], "단일")
        self.assertEqual(rule["mix"], "[D_MIX]추가 구성성분")
        self.assertEqual(rule["mixture_mix"], "")
        self.assertEqual(rule["left_m_codes"], ["M_BASE", "M_MIX"])
        self.assertEqual(rule["reason"], "테스트 사유")
        self.assertEqual(rule["conditions"], "테스트 조건")
        self.assertEqual(rule["notification_date"], "20260101")

    def test_single_source_row_still_builds_m_to_d_mapping(self):
        raw = {
            "source": "DUR fixture",
            "retrieved_at": "2026-11-11T00:00:00+00:00",
            "total_count": 1,
            "items": [{
                "TYPE_NAME": "병용금기",
                "DEL_YN": "정상",
                "INGR_CODE": "D_LEFT",
                "MIXTURE_INGR_CODE": "D_RIGHT",
                "ORI": "[M_LEFT]",
                "MIXTURE_ORI": "[M_RIGHT]",
                "MIX_TYPE": "단일",
                "MIXTURE_MIX_TYPE": "단일",
                "INGR_KOR_NAME": "왼쪽 성분",
                "MIXTURE_INGR_KOR_NAME": "오른쪽 성분",
                "PROHBT_CONTENT": "테스트 사유",
                "REMARK": "",
                "NOTIFICATION_DATE": "20260101",
                "MIX": "",
                "MIXTURE_MIX": "",
            }],
        }

        result = build_mapping(raw)

        self.assertEqual(len(result["rules"]), 1)
        self.assertEqual(result["compound_rules"], [])
        self.assertEqual(result["m_to_d"]["M_LEFT"], ["D_LEFT"])
        self.assertEqual(result["m_to_d"]["M_RIGHT"], ["D_RIGHT"])


if __name__ == "__main__":
    unittest.main()
