"""복합 DUR 규칙 원천 변환 회귀 테스트."""

import unittest

from app.services.dur_mapping import build_compound_components, build_mapping


class DURMappingTests(unittest.TestCase):
    def test_unnamed_ori_identifiers_keep_compound_mapping_unresolved(self):
        for identifier in ("M000003", "A000003", "I000003", "M000001"):
            for name in ("", "   "):
                with self.subTest(identifier=identifier, name=name):
                    _, complete, issue = build_compound_components(
                        "D000001", "기본성분", "복합",
                        "[D000002]추가성분",
                        "[M000001]기본성분/[M000002]추가성분/"
                        f"[{identifier}]{name}",
                        # A known identifier still needs its source name.
                        {"M000003": {"D000001"}},
                    )

                    self.assertFalse(complete)
                    self.assertIn(identifier, issue)

    def test_unnamed_mix_components_keep_compound_mapping_unresolved(self):
        for missing_code in ("D000003", "D000002"):
            for name in ("", "   "):
                with self.subTest(code=missing_code, name=name):
                    _, complete, issue = build_compound_components(
                        "D000001", "기본성분", "복합",
                        f"[D000002]추가성분/[{missing_code}]{name}",
                        "[M000001]기본성분/[M000002]추가성분",
                    )

                    self.assertFalse(complete)
                    self.assertIn(missing_code, issue)

    def test_compound_source_fields_are_preserved(self):
        raw = {
            "source": "DUR fixture",
            "retrieved_at": "2026-11-11T00:00:00+00:00",
            "total_count": 1,
            "items": [{
                "TYPE_NAME": "병용금기",
                "DEL_YN": "정상",
                "INGR_CODE": "D000747",
                "MIXTURE_INGR_CODE": "D000650",
                "ORI": "[M000001]주석산에르고타민/[M000002]에르고타민타르타르산염/[M000003]카페인무수물",
                "MIXTURE_ORI": "[M000004]호박산수마트립탄/[M000005]수마트립탄숙신산염",
                "MIX_TYPE": "복합",
                "MIXTURE_MIX_TYPE": "단일",
                "INGR_KOR_NAME": "에르고타민",
                "MIXTURE_INGR_KOR_NAME": "수마트립탄",
                "PROHBT_CONTENT": "테스트 사유",
                "REMARK": "테스트 조건",
                "NOTIFICATION_DATE": "20260101",
                "MIX": "[D001266]Anhydrous Caffeine(카페인무수물)",
                "MIXTURE_MIX": "",
            }],
        }

        result = build_mapping(raw)

        self.assertEqual(result["rules"], [])
        self.assertEqual(len(result["compound_rules"]), 1)
        rule = result["compound_rules"][0]

        self.assertEqual(rule["left_mix_type"], "복합")
        self.assertEqual(rule["right_mix_type"], "단일")
        self.assertEqual(rule["mix"], "[D001266]Anhydrous Caffeine(카페인무수물)")
        self.assertEqual(rule["mixture_mix"], "")
        self.assertEqual(rule["left_m_codes"], ["M000001", "M000002", "M000003"])
        self.assertTrue(rule["left_component_mapping_complete"])
        self.assertTrue(rule["right_component_mapping_complete"])
        self.assertEqual(
            rule["left_components"],
            [
                {"dur_code": "D000747", "name": "에르고타민", "ingredient_codes": ["M000001", "M000002"], "m_codes": ["M000001", "M000002"], "other_identifiers": []},
                {"dur_code": "D001266", "name": "카페인무수물", "ingredient_codes": ["M000003"], "m_codes": ["M000003"], "other_identifiers": []},
            ],
        )
        self.assertEqual(rule["right_components"][0]["dur_code"], "D000650")
        self.assertEqual(rule["right_components"][0]["m_codes"], ["M000004", "M000005"])
        self.assertEqual(rule["reason"], "테스트 사유")
        self.assertEqual(rule["conditions"], "테스트 조건")
        self.assertEqual(rule["notification_date"], "20260101")

    def test_exact_component_name_wins_over_longer_substring_match(self):
        raw = {
            "source": "DUR fixture",
            "retrieved_at": "2026-11-11T00:00:00+00:00",
            "total_count": 1,
            "items": [{
                "TYPE_NAME": "병용금기",
                "DEL_YN": "정상",
                "INGR_CODE": "D000747",
                "MIXTURE_INGR_CODE": "D000650",
                "ORI": "[M000001]에르고타민/[M000002]에르고타민타르타르산염",
                "MIXTURE_ORI": "[M000003]수마트립탄",
                "MIX_TYPE": "복합",
                "MIXTURE_MIX_TYPE": "단일",
                "INGR_KOR_NAME": "에르고타민",
                "MIXTURE_INGR_KOR_NAME": "수마트립탄",
                "PROHBT_CONTENT": "테스트 사유",
                "REMARK": "",
                "NOTIFICATION_DATE": "20260101",
                "MIX": "[D001266]에르고타민타르타르산염",
                "MIXTURE_MIX": "",
            }],
        }

        result = build_mapping(raw)
        rule = result["compound_rules"][0]

        self.assertTrue(rule["left_component_mapping_complete"])
        self.assertEqual(
            rule["left_components"][0]["m_codes"],
            ["M000001"],
        )
        self.assertEqual(
            rule["left_components"][1]["m_codes"],
            ["M000002"],
        )

    def test_a_identifier_is_preserved_but_not_used_as_runtime_m_code(self):
        raw = {
            "source": "DUR fixture",
            "retrieved_at": "2026-11-11T00:00:00+00:00",
            "total_count": 1,
            "items": [{
                "TYPE_NAME": "병용금기",
                "DEL_YN": "정상",
                "INGR_CODE": "D000747",
                "MIXTURE_INGR_CODE": "D000650",
                "ORI": "[A000001]에르고타민/[M000002]카페인무수물",
                "MIXTURE_ORI": "[M000003]수마트립탄",
                "MIX_TYPE": "복합",
                "MIXTURE_MIX_TYPE": "단일",
                "INGR_KOR_NAME": "에르고타민",
                "MIXTURE_INGR_KOR_NAME": "수마트립탄",
                "PROHBT_CONTENT": "테스트 사유",
                "REMARK": "",
                "NOTIFICATION_DATE": "20260101",
                "MIX": "[D001266]Caffeine(카페인무수물)",
                "MIXTURE_MIX": "",
            }],
        }

        result = build_mapping(raw)
        rule = result["compound_rules"][0]

        self.assertEqual(rule["left_components"][0]["ingredient_codes"], ["A000001"])
        self.assertEqual(rule["left_components"][0]["other_identifiers"], ["A000001"])
        self.assertEqual(rule["left_components"][0]["m_codes"], [])
        self.assertFalse(rule["left_component_mapping_complete"])
        self.assertIn("M 원료코드가 없는 구성성분", rule["left_component_mapping_issue"])

    def test_confirmed_name_alias_matches_compound_component(self):
        raw = {
            "source": "DUR fixture",
            "retrieved_at": "2026-11-11T00:00:00+00:00",
            "total_count": 1,
            "items": [{
                "TYPE_NAME": "병용금기",
                "DEL_YN": "정상",
                "INGR_CODE": "D000733",
                "MIXTURE_INGR_CODE": "D000556",
                "ORI": "[M000001]초산시프로테론/[M000002]에치닐에스트라디올",
                "MIXTURE_ORI": "[M000003]에토노게스트렐",
                "MIX_TYPE": "복합",
                "MIXTURE_MIX_TYPE": "단일",
                "INGR_KOR_NAME": "시프로테론",
                "MIXTURE_INGR_KOR_NAME": "에토노게스트렐",
                "PROHBT_CONTENT": "테스트 사유",
                "REMARK": "",
                "NOTIFICATION_DATE": "20260101",
                "MIX": "[D000749]Ethinyl Estradiol(에티닐 에스트라디올)",
                "MIXTURE_MIX": "",
            }],
        }

        result = build_mapping(raw)
        rule = result["compound_rules"][0]

        self.assertTrue(rule["left_component_mapping_complete"])
        self.assertEqual(
            rule["left_components"][1]["dur_code"],
            "D000749",
        )
        self.assertEqual(
            rule["left_components"][1]["m_codes"],
            ["M000002"],
        )

    def test_single_ingredient_identifier_mapping_precedes_name_matching(self):
        raw = {
            "source": "DUR fixture",
            "retrieved_at": "2026-11-11T00:00:00+00:00",
            "total_count": 2,
            "items": [
                {
                    "TYPE_NAME": "병용금기",
                    "DEL_YN": "정상",
                    "INGR_CODE": "D001071",
                    "MIXTURE_INGR_CODE": "D000259",
                    "ORI": "[M000010]공식 단일성분 표기",
                    "MIXTURE_ORI": "[M000011]대조 성분",
                    "MIX_TYPE": "단일",
                    "MIXTURE_MIX_TYPE": "단일",
                    "INGR_KOR_NAME": "소포스부비르",
                    "MIXTURE_INGR_KOR_NAME": "대조 성분",
                    "PROHBT_CONTENT": "기준 행",
                    "REMARK": "",
                    "NOTIFICATION_DATE": "20260101",
                    "MIX": "",
                    "MIXTURE_MIX": "",
                },
                {
                    "TYPE_NAME": "병용금기",
                    "DEL_YN": "정상",
                    "INGR_CODE": "D000747",
                    "MIXTURE_INGR_CODE": "D000650",
                    "ORI": "[M000010]다른 이름 표기/[M000012]기본 성분",
                    "MIXTURE_ORI": "[M000013]대조 성분",
                    "MIX_TYPE": "복합",
                    "MIXTURE_MIX_TYPE": "단일",
                    "INGR_KOR_NAME": "기본 성분",
                    "MIXTURE_INGR_KOR_NAME": "대조 성분",
                    "PROHBT_CONTENT": "복합 행",
                    "REMARK": "",
                    "NOTIFICATION_DATE": "20260101",
                    "MIX": "[D001071]Sofosbuvir(소포스부비르)",
                    "MIXTURE_MIX": "",
                },
            ],
        }

        result = build_mapping(raw)
        compound_rule = result["compound_rules"][0]

        self.assertTrue(compound_rule["left_component_mapping_complete"])
        self.assertEqual(
            compound_rule["left_components"][1]["dur_code"],
            "D001071",
        )
        self.assertEqual(
            compound_rule["left_components"][1]["m_codes"],
            ["M000010"],
        )

    def test_single_source_row_still_builds_m_to_d_mapping(self):
        raw = {
            "source": "DUR fixture",
            "retrieved_at": "2026-11-11T00:00:00+00:00",
            "total_count": 1,
            "items": [{
                "TYPE_NAME": "병용금기",
                "DEL_YN": "정상",
                "INGR_CODE": "D000004",
                "MIXTURE_INGR_CODE": "D000005",
                "ORI": "[M000004]",
                "MIXTURE_ORI": "[M000005]",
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
        self.assertEqual(result["m_to_d"]["M000004"], ["D000004"])
        self.assertEqual(result["m_to_d"]["M000005"], ["D000005"])


if __name__ == "__main__":
    unittest.main()
