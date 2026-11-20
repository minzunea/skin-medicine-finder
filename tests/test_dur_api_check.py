"""공식 DUR API 기반 병용금기 검사 경로의 회귀 테스트."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.services.duplicates import Drug, Ingredient
from app.services.dur_api_check import check_selected_with_api
from app.services.dur_mapping import build_mapping


class DURAPICheckTests(unittest.TestCase):

    def setUp(self):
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

    def run_check(self, selected, drugs, metadata=None, mapping=None):
        if metadata is None:
            metadata = {
                "sample": False,
                "issues": [],
            }

        with (
            patch(
                "app.services.dur_api_check.load_dur_mapping",
                return_value=mapping or self.mapping,
            ),
            patch(
                "app.services.dur_api_check.fetch_selected_drugs",
                return_value=(drugs, metadata),
            ),
        ):
            return check_selected_with_api(selected)

    def test_known_contraindication_is_found(self):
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
        self.assertEqual(relation["rule_type"], "single")

    def test_a_i_only_compound_sides_do_not_block_supported_rules(self):
        for side in ("left", "right"):
            with self.subTest(side=side), tempfile.TemporaryDirectory() as tmp:
                row = {
                    "TYPE_NAME": "병용금기", "DEL_YN": "정상",
                    "INGR_CODE": "D000001",
                    "MIXTURE_INGR_CODE": "D000003",
                    "INGR_KOR_NAME": "기본 성분",
                    "MIXTURE_INGR_KOR_NAME": "상대 성분",
                    "MIX_TYPE": "복합", "MIXTURE_MIX_TYPE": "단일",
                    "MIX": "[D000002]추가 구성성분", "MIXTURE_MIX": "",
                    "ORI": "[M000001]기본 성분/[M000002]추가 구성성분",
                    "MIXTURE_ORI": "[M000003]상대 성분",
                }
                if side == "left":
                    row["ORI"] = "[A000001]기본 성분/[I000002]추가 구성성분"
                else:
                    row["MIXTURE_ORI"] = "[A000003]상대 성분/[I000003]상대 성분"
                partial = build_mapping({"total_count": 1, "items": [row]})
                mapping = self.compound_mapping()
                mapping["compound_rules"].extend(partial["compound_rules"])
                mapping["rules"] = self.mapping["rules"]
                mapping["source_total_count"] = 3
                # Even an otherwise verified snapshot must remain incomplete.
                mapping["mapping_complete"] = True
                path = Path(tmp) / "mapping.json"
                path.write_text(json.dumps(mapping), encoding="utf-8")
                drugs = {
                    **self.drugs,
                    "100": Drug("100", "복합제", (
                        Ingredient("M000001", "기본 성분"),
                        Ingredient("M000002", "추가 구성성분"),
                    ), True),
                    "200": Drug("200", "상대 약", (
                        Ingredient("M000003", "상대 성분"),
                    ), True),
                }
                with (
                    patch.dict(os.environ, {"DUR_MAPPING_PATH": str(path)}),
                    patch("app.services.dur_api_check.fetch_selected_drugs",
                          return_value=(drugs, {"sample": False, "issues": []})),
                ):
                    result = check_selected_with_api(list(drugs))

                self.assertTrue(result["found"])
                self.assertFalse(result["complete"])
                self.assertEqual(
                    {r["rule_type"] for r in result["relations"]},
                    {"single", "compound"},
                )
                self.assertEqual(len(result["relations"]), 2)
                self.assertEqual(result["compound_coverage"], {
                    "total": 2, "evaluable": 1, "unresolved": 1,
                })

    def test_missing_data_is_not_reported_as_safe(self):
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
        self.assertIn("복합 DUR 규칙", issues)
        self.assertIn("매핑", issues)

    def test_unmapped_source_rows_override_mapping_complete_flag(self):
        single_row = {
            "TYPE_NAME": "병용금기", "DEL_YN": "정상",
            "INGR_CODE": "D000001", "MIXTURE_INGR_CODE": "D000002",
            "MIX_TYPE": "단일", "MIXTURE_MIX_TYPE": "단일",
            "ORI": "[M000001]기본 성분", "MIXTURE_ORI": "[M000002]상대 성분",
        }
        cases = (
            ({"INGR_CODE": ""}, "DUR 성분코드 미확인"),
            ({"MIX_TYPE": "복합", "ORI": ""}, "복합 DUR 구성성분 식별자 미확인"),
        )
        for changes, reason in cases:
            with self.subTest(reason=reason):
                mapping = build_mapping({
                    "total_count": 2,
                    "items": [single_row, {**single_row, **changes}],
                })
                self.assertEqual(mapping["skipped_rows"][0]["reason"], reason)
                mapping["mapping_complete"] = True

                result = self.run_check(list(self.drugs), self.drugs, mapping=mapping)

                self.assertFalse(result["found"])
                self.assertFalse(result["complete"])
                self.assertEqual(result["status"], "unverified")
                self.assertTrue(any("미지원 DUR 규칙" in x for x in result["issues"]))

    def compound_mapping(self):
        return {
            "source": "DUR compound fixture",
            "retrieved_at": "2026-11-11T00:00:00+00:00",
            "source_total_count": 1,
            "mapping_complete": True,
            "m_to_d": {
                "M000001": ["D000001"],
                "M000002": ["D000002"],
                "M000003": ["D000003"],
            },
            "rules": [],
            "compound_rules": [
                {
                    "row": 17,
                    "left_dur_code": "D000001",
                    "right_dur_code": "D000003",
                    "left_m_codes": ["M000001", "M000002"],
                    "right_m_codes": ["M000003"],
                    "left_mix_type": "복합",
                    "right_mix_type": "단일",
                    "left_name": "기본 성분",
                    "right_name": "상대 성분",
                    "left_component_mapping_complete": True,
                    "right_component_mapping_complete": True,
                    "left_component_mapping_issue": None,
                    "right_component_mapping_issue": None,
                    "left_components": [
                        {"dur_code": "D000001", "name": "기본 성분", "ingredient_codes": ["M000001"], "m_codes": ["M000001"], "other_identifiers": []},
                        {"dur_code": "D000002", "name": "추가 구성성분", "ingredient_codes": ["M000002"], "m_codes": ["M000002"], "other_identifiers": []},
                    ],
                    "right_components": [
                        {"dur_code": "D000003", "name": "상대 성분", "ingredient_codes": ["M000003"], "m_codes": ["M000003"], "other_identifiers": []},
                    ],
                    "reason": "복합 규칙 테스트 사유",
                    "conditions": "",
                    "notification_date": "20260101",
                    "source": "DUR compound fixture",
                    "mix": "[D000002]추가 구성성분",
                    "mixture_mix": "",
                }
            ],
            "skipped_rows": [],
        }

    def test_compound_rule_requires_all_constituents_in_one_drug(self):
        mapping = self.compound_mapping()
        drugs = {
            "100": Drug(
                "100",
                "복합제",
                (
                    Ingredient("M000001", "기본 성분"),
                    Ingredient("M000002", "추가 구성성분"),
                ),
                True,
            ),
            "200": Drug(
                "200",
                "상대 약",
                (Ingredient("M000003", "상대 성분"),),
                True,
            ),
        }

        result = self.run_check(
            ["100", "200"],
            drugs,
            mapping=mapping,
        )

        self.assertTrue(result["found"])
        self.assertTrue(result["complete"])
        self.assertEqual(result["compound_coverage"], {
            "total": 1,
            "evaluable": 1,
            "unresolved": 0,
        })
        self.assertEqual(len(result["relations"]), 1)
        relation = result["relations"][0]
        self.assertEqual(relation["rule_type"], "compound")
        self.assertEqual(relation["source_row"], 17)
        self.assertEqual(len(relation["drug_pairs"]), 1)

    def test_compound_evaluation_uses_component_groups_not_single_rule_map(self):
        mapping = self.compound_mapping()
        # Compound membership must come from component groups built from ORI names.
        # The single-rule map intentionally contains no entries for these M codes.
        mapping["m_to_d"] = {}
        drugs = {
            "100": Drug(
                "100",
                "복합제",
                (
                    Ingredient("M000001", "기본 성분"),
                    Ingredient("M000002", "추가 구성성분"),
                ),
                True,
            ),
            "200": Drug(
                "200",
                "상대 약",
                (Ingredient("M000003", "상대 성분"),),
                True,
            ),
        }

        result = self.run_check(
            ["100", "200"],
            drugs,
            mapping=mapping,
        )

        self.assertTrue(result["found"])
        self.assertEqual(result["compound_coverage"]["evaluable"], 1)
        self.assertEqual(result["compound_coverage"]["unresolved"], 0)
        self.assertEqual(result["relations"][0]["rule_type"], "compound")

    def test_compound_rule_does_not_match_split_or_missing_constituents(self):
        mapping = self.compound_mapping()
        drugs = {
            "100": Drug(
                "100",
                "기본 성분만 있는 약",
                (Ingredient("M000001", "기본 성분"),),
                True,
            ),
            "101": Drug(
                "101",
                "추가 구성성분만 있는 약",
                (Ingredient("M000002", "추가 구성성분"),),
                True,
            ),
            "200": Drug(
                "200",
                "상대 약",
                (Ingredient("M000003", "상대 성분"),),
                True,
            ),
        }

        result = self.run_check(
            ["100", "101", "200"],
            drugs,
            mapping=mapping,
        )

        self.assertFalse(result["found"])
        self.assertTrue(result["complete"])
        self.assertEqual(result["relations"], [])

    def test_compound_rule_with_incomplete_product_is_not_declared_safe(self):
        mapping = self.compound_mapping()
        drugs = {
            "100": Drug(
                "100",
                "일부 성분만 확인된 복합제",
                (Ingredient("M000001", "기본 성분"),),
                False,
            ),
            "200": Drug(
                "200",
                "상대 약",
                (Ingredient("M000003", "상대 성분"),),
                True,
            ),
        }

        result = self.run_check(
            ["100", "200"],
            drugs,
            mapping=mapping,
        )

        self.assertFalse(result["found"])
        self.assertFalse(result["complete"])
        self.assertEqual(result["status"], "unverified")

    def test_ambiguous_compound_mapping_is_not_evaluated(self):
        mapping = self.compound_mapping()
        # 하나의 M 코드가 서로 다른 구성성분 그룹에 중복 배정된 잘못된 규칙
        mapping["compound_rules"][0]["left_components"][1]["m_codes"] = [
            "M000001"
        ]

        drugs = {
            "100": Drug(
                "100",
                "복합제",
                (
                    Ingredient("M000001", "기본 성분"),
                    Ingredient("M000002", "추가 구성성분"),
                ),
                True,
            ),
            "200": Drug(
                "200",
                "상대 약",
                (Ingredient("M000003", "상대 성분"),),
                True,
            ),
        }

        result = self.run_check(
            ["100", "200"],
            drugs,
            mapping=mapping,
        )

        self.assertFalse(result["found"])
        self.assertFalse(result["complete"])
        self.assertEqual(result["compound_coverage"]["unresolved"], 1)
        self.assertTrue(any("복합 DUR 규칙" in x for x in result["issues"]))


if __name__ == "__main__":
    unittest.main()
