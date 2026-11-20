"""공통 M 원료코드와 공식 DUR API 병용금기 규칙 비교."""

import json
import os
import re
from collections import defaultdict
from pathlib import Path

from app.services.ingredient_data import fetch_selected_drugs


DUR_CODE_PATTERN = re.compile(r"\[(D\d+)\]")


class DURMappingUnavailable(Exception):
    pass


def _extract_dur_codes(value):
    """복합제 표시 문자열에서 명시된 DUR 성분코드를 보존 순서대로 추출한다."""
    if not isinstance(value, str):
        return []
    return list(dict.fromkeys(DUR_CODE_PATTERN.findall(value)))


def _has_distinct_assignment(candidate_map):
    """각 DUR 구성성분을 서로 다른 M 원료코드에 배정할 수 있는지 확인한다."""
    ordered = sorted(
        candidate_map,
        key=lambda code: (len(candidate_map[code]), code),
    )

    def assign(index, used):
        if index == len(ordered):
            return True

        code = ordered[index]
        for m_code in sorted(candidate_map[code] - used):
            if assign(index + 1, used | {m_code}):
                return True
        return False

    return bool(ordered) and assign(0, set())


def _compile_compound_side(rule, side, m_to_d=None):
    """분리된 DUR 구성성분별 M 원료코드 그룹을 검사 가능한 형태로 만든다.

    한 구성성분에 대응하는 여러 M 코드는 대체 후보(OR)로 취급한다.
    서로 다른 DUR 구성성분은 모두 확인되어야 한다(AND).
    """
    dur_code = str(rule.get(f"{side}_dur_code") or "").strip()
    components = rule.get(f"{side}_components")
    complete_key = f"{side}_component_mapping_complete"
    issue_key = f"{side}_component_mapping_issue"

    if not dur_code.startswith("D"):
        return None, f"{side} 측 DUR 성분코드가 올바르지 않습니다."

    if rule.get(complete_key) is not True:
        detail = str(rule.get(issue_key) or "").strip()
        return None, (
            f"{side} 측 구성성분 코드 매핑이 불완전합니다."
            + (f" {detail}" if detail else "")
        )

    if not isinstance(components, list) or not components:
        return None, f"{side} 측 구성성분별 코드 그룹이 없습니다."

    candidates = {}
    for component in components:
        if not isinstance(component, dict):
            return None, f"{side} 측 구성성분 자료 형식이 올바르지 않습니다."

        component_code = str(component.get("dur_code") or "").strip()
        m_codes = component.get("m_codes")

        if not component_code.startswith("D"):
            return None, f"{side} 측 구성성분 DUR 코드가 올바르지 않습니다."
        if component_code in candidates:
            return None, f"{side} 측 구성성분 DUR 코드가 중복됩니다."
        if not isinstance(m_codes, list) or not m_codes:
            return None, (
                f"{side} 측 구성성분 {component_code}의 M 원료코드가 없습니다."
            )

        code_set = {
            str(code or "").strip()
            for code in m_codes
            if str(code or "").strip()
        }
        if len(code_set) != len(m_codes):
            return None, f"{side} 측 구성성분 {component_code}의 M 코드가 중복되거나 비어 있습니다."

        candidates[component_code] = code_set

    if dur_code not in candidates:
        return None, f"{side} 측 기본 DUR 성분 {dur_code}의 코드 그룹이 없습니다."

    if not _has_distinct_assignment(candidates):
        return None, (
            f"{side} 측 서로 다른 DUR 구성성분을 M 원료코드로 구분할 수 없습니다."
        )

    return {
        "side": side,
        "base_code": dur_code,
        "required_codes": list(candidates),
        "candidate_m_codes": candidates,
        "components": [
            {
                "dur_code": component["dur_code"],
                "name": str(component.get("name") or component["dur_code"]),
            }
            for component in components
        ],
        "name": str(rule.get(f"{side}_name") or dur_code),
    }, None


def _matches_compound_side(compiled_side, drug):
    """한 품목 안에 복합 측의 모든 구성성분이 함께 있는지 3값으로 평가한다.

    True: 각 구성성분 그룹에서 하나 이상의 M 코드가 확인됨
    False: 품목 성분 전체를 확인했으며 조건이 성립하지 않음
    None: 품목 성분 또는 규칙 매핑이 불완전함
    """
    if compiled_side is None or drug is None:
        return None

    ingredients = getattr(drug, "ingredients", ())
    actual_codes = {
        str(ingredient.code).strip()
        for ingredient in ingredients
        if getattr(ingredient, "code", None)
    }

    candidate_map = compiled_side["candidate_m_codes"]
    actual_candidates = {
        dur_code: m_codes & actual_codes
        for dur_code, m_codes in candidate_map.items()
    }

    if _has_distinct_assignment(actual_candidates):
        return True

    if not getattr(drug, "complete", False):
        return None

    return False


def load_dur_mapping():
    path = Path(
        os.environ.get(
            "DUR_MAPPING_PATH",
            "data/dur/dur_mapping.json",
        )
    )

    if not path.is_file():
        raise DURMappingUnavailable(
            "DUR API 매핑 파일이 없습니다."
        )

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DURMappingUnavailable(
            "DUR API 매핑 파일을 읽지 못했습니다."
        ) from exc

    required = (
        "rules",
        "m_to_d",
        "compound_rules",
        "skipped_rows",
        "source_total_count",
        "mapping_complete",
    )

    if (
        not isinstance(data, dict)
        or any(key not in data for key in required)
        or not isinstance(data["rules"], list)
        or not isinstance(data["m_to_d"], dict)
        or not isinstance(data["compound_rules"], list)
        or not isinstance(data["skipped_rows"], list)
        or not isinstance(data["source_total_count"], int)
        or not isinstance(data["mapping_complete"], bool)
        or data["source_total_count"] != (
            len(data["rules"])
            + len(data["compound_rules"])
            + len(data["skipped_rows"])
        )
    ):
        raise DURMappingUnavailable(
            "DUR API 매핑 자료의 구조 또는 건수가 올바르지 않습니다."
        )

    if not data["rules"] and not data["compound_rules"]:
        raise DURMappingUnavailable(
            "비교 가능한 DUR 규칙이 없습니다."
        )

    for rule in data["rules"]:
        if (
            not isinstance(rule, dict)
            or not isinstance(rule.get("left_m_codes"), list)
            or not isinstance(rule.get("right_m_codes"), list)
            or not rule["left_m_codes"]
            or not rule["right_m_codes"]
        ):
            raise DURMappingUnavailable(
                "DUR 규칙의 원료코드 구조가 올바르지 않습니다."
            )

    for rule in data["compound_rules"]:
        # A/I-only sides are valid source records with unresolved M mappings.
        # Leave them to per-rule compilation instead of disabling all checks.
        if (
            not isinstance(rule, dict)
            or not isinstance(rule.get("left_m_codes"), list)
            or not isinstance(rule.get("right_m_codes"), list)
        ):
            raise DURMappingUnavailable(
                "복합 DUR 규칙의 원료코드 구조가 올바르지 않습니다."
            )

    for m_code, dur_codes in data["m_to_d"].items():
        if (
            not isinstance(m_code, str)
            or not isinstance(dur_codes, list)
            or any(not isinstance(code, str) for code in dur_codes)
        ):
            raise DURMappingUnavailable(
                "M 원료코드와 DUR 성분코드 매핑 구조가 올바르지 않습니다."
            )

    return data


def _pair_names(pair_key, drugs):
    return [
        {
            "item_seq": item_seq,
            "name": drugs[item_seq].name,
        }
        for item_seq in pair_key
    ]


def _add_finding(findings, key, payload, matched_pairs):
    if key not in findings:
        findings[key] = {
            **payload,
            "drug_pairs": {},
        }
    findings[key]["drug_pairs"].update(matched_pairs)


def evaluate_api_mapping(selected, drugs, metadata, mapping):
    """단일 규칙과 조건을 해석할 수 있는 복합 규칙을 평가한다."""

    issues = []
    medicines = []
    per_m_code = defaultdict(list)
    drugs_by_seq = {}

    for item_seq in selected:
        drug = drugs.get(item_seq)

        if drug is None:
            medicines.append({
                "item_seq": item_seq,
                "name": item_seq,
                "ingredients": [],
                "ingredients_complete": False,
            })
            issues.append(
                f"품목 {item_seq}: 성분 조회 결과 없음"
            )
            continue

        drugs_by_seq[item_seq] = drug
        ingredients = [
            {
                "code": ing.code,
                "name": ing.name,
                "amount": None,
                "unit": None,
                "basis": None,
            }
            for ing in drug.ingredients
        ]

        medicines.append({
            "item_seq": item_seq,
            "name": drug.name,
            "ingredients": ingredients,
            "ingredients_complete": bool(drug.complete),
        })

        if not drug.complete or not drug.ingredients:
            issues.append(
                f"품목 {item_seq}: 전체 유효성분 확인 미완료"
            )

        for ing in drug.ingredients:
            if not ing.code or not ing.name:
                issues.append(
                    f"품목 {item_seq}: 성분코드 또는 성분명 누락"
                )
                continue

            per_m_code[ing.code].append({
                "item_seq": item_seq,
                "drug_name": drug.name,
                "code": ing.code,
                "name": ing.name,
            })

    # 공통 성분 API의 오류와 표본 사용 여부를 보존한다.
    for issue in metadata.get("issues", []):
        issues.append(
            f"품목 {issue.get('item_seq')}: "
            f"{issue.get('message', '성분 자료 미확인')}"
        )

    if metadata.get("sample"):
        issues.append(
            "공통 성분 자료는 실제 조회가 아닌 고정 시연 표본입니다."
        )

    unmapped_count = sum(
        1
        for row in mapping["skipped_rows"]
        if row.get("reason") in {
            "DUR 코드 또는 M 원료코드 미확인",
            "DUR 성분코드 미확인",
            "복합 DUR 구성성분 식별자 미확인",
        }
    )

    if unmapped_count:
        issues.append(
            f"원료코드 매핑 미지원 DUR 규칙 "
            f"{unmapped_count}건은 검사에서 제외되었습니다."
        )

    if not mapping["mapping_complete"]:
        issues.append(
            "전체 DUR 성분 매핑 및 관계 조회 완전성은 확인되지 않았습니다."
        )

    findings = {}

    # 1. 기존 단일 성분 규칙
    for rule in mapping["rules"]:
        left_matches = []
        right_matches = []

        for code in rule["left_m_codes"]:
            left_matches.extend(per_m_code.get(code, []))

        for code in rule["right_m_codes"]:
            right_matches.extend(per_m_code.get(code, []))

        if not left_matches or not right_matches:
            continue

        matched_pairs = {}

        for left in left_matches:
            for right in right_matches:
                if left["item_seq"] == right["item_seq"]:
                    continue

                pair_key = tuple(sorted((
                    left["item_seq"],
                    right["item_seq"],
                )))
                matched_pairs[pair_key] = _pair_names(
                    pair_key, drugs_by_seq
                )

        if not matched_pairs:
            continue

        code_names = {
            rule["left_dur_code"]: (
                rule.get("left_name") or rule["left_dur_code"]
            ),
            rule["right_dur_code"]: (
                rule.get("right_name") or rule["right_dur_code"]
            ),
        }
        code_pair = tuple(sorted(code_names))

        key = (
            "single",
            code_pair,
            rule.get("reason") or "",
            rule.get("conditions") or "",
            rule.get("notification_date") or "",
        )

        _add_finding(
            findings,
            key,
            {
                "codes": code_pair,
                "ingredient_names": [
                    code_names[code] for code in code_pair
                ],
                "reason": rule.get("reason") or "상세 사유 없음",
                "conditions": rule.get("conditions") or "별도 조건 미기재",
                "source": rule.get("source") or mapping.get("source"),
                "as_of": rule.get("notification_date") or "고시일 미확인",
                "condition_scope": (
                    "단일 성분 규칙의 코드 일치로 발견한 관계입니다. "
                    "실제 복용량과 환자별 적용 조건은 판정하지 않습니다."
                ),
                "rule_type": "single",
            },
            matched_pairs,
        )

    # 2. 복합 성분 규칙
    compound_evaluable = 0
    compound_unresolved = 0
    compound_unresolved_reasons = defaultdict(int)

    for rule in mapping["compound_rules"]:
        left_side, left_issue = _compile_compound_side(
            rule, "left", mapping["m_to_d"]
        )
        right_side, right_issue = _compile_compound_side(
            rule, "right", mapping["m_to_d"]
        )

        if left_side is None or right_side is None:
            compound_unresolved += 1
            if left_issue:
                compound_unresolved_reasons[left_issue] += 1
            if right_issue:
                compound_unresolved_reasons[right_issue] += 1
            continue

        compound_evaluable += 1
        left_hits = [
            item_seq
            for item_seq, drug in drugs_by_seq.items()
            if _matches_compound_side(left_side, drug) is True
        ]
        right_hits = [
            item_seq
            for item_seq, drug in drugs_by_seq.items()
            if _matches_compound_side(right_side, drug) is True
        ]

        if not left_hits or not right_hits:
            continue

        matched_pairs = {}
        for left_seq in left_hits:
            for right_seq in right_hits:
                if left_seq == right_seq:
                    continue

                pair_key = tuple(sorted((left_seq, right_seq)))
                matched_pairs[pair_key] = _pair_names(
                    pair_key, drugs_by_seq
                )

        if not matched_pairs:
            continue

        code_names = {
            rule["left_dur_code"]: (
                rule.get("left_name") or rule["left_dur_code"]
            ),
            rule["right_dur_code"]: (
                rule.get("right_name") or rule["right_dur_code"]
            ),
        }
        code_pair = tuple(sorted(code_names))
        key = (
            "compound",
            code_pair,
            rule.get("reason") or "",
            rule.get("conditions") or "",
            rule.get("notification_date") or "",
            rule.get("row"),
        )

        _add_finding(
            findings,
            key,
            {
                "codes": code_pair,
                "ingredient_names": [
                    code_names[code] for code in code_pair
                ],
                "reason": rule.get("reason") or "상세 사유 없음",
                "conditions": rule.get("conditions") or "별도 조건 미기재",
                "source": rule.get("source") or mapping.get("source"),
                "as_of": rule.get("notification_date") or "고시일 미확인",
                "condition_scope": (
                    "복합 규칙의 각 구성성분이 같은 품목 안에서 모두 확인되고, "
                    "반대쪽 구성성분은 다른 품목에서 확인된 관계입니다. "
                    "실제 복용량과 환자별 적용 조건은 판정하지 않습니다."
                ),
                "rule_type": "compound",
                "source_row": rule.get("row"),
                "compound_components": {
                    "left": [
                        {
                            "dur_code": component["dur_code"],
                            "name": component["name"],
                        }
                        for component in left_side["components"]
                    ],
                    "right": [
                        {
                            "dur_code": component["dur_code"],
                            "name": component["name"],
                        }
                        for component in right_side["components"]
                    ],
                },
            },
            matched_pairs,
        )

    if compound_unresolved:
        issues.append(
            f"복합 DUR 규칙 {compound_unresolved}건은 구성성분별 코드 매핑이 "
            "불충분해 자동 판정할 수 없습니다."
        )
        for reason, count in sorted(
            compound_unresolved_reasons.items(),
            key=lambda item: (-item[1], item[0]),
        )[:5]:
            issues.append(
                f"복합 규칙 미해결 원인 {count}회: {reason}"
            )

    relations = []

    for finding in findings.values():
        finding["drug_pairs"] = [
            pair
            for _, pair in sorted(finding["drug_pairs"].items())
        ]
        relations.append(finding)

    relations.sort(key=lambda x: (
        x["codes"],
        x["reason"],
        x.get("rule_type", ""),
    ))

    complete = not issues

    return {
        "items": selected,
        "medicines": medicines,
        "relations": relations,
        "found": bool(relations),
        "complete": complete,
        "issues": list(dict.fromkeys(issues)),
        "compound_coverage": {
            "total": len(mapping["compound_rules"]),
            "evaluable": compound_evaluable,
            "unresolved": compound_unresolved,
        },
        "dosage_limitations": [
            "공통 성분 조회 객체에 함량·단위·기준단위가 없어 "
            "용량 조건 판정은 수행하지 않았습니다."
        ],
        "status": (
            "found" if relations
            else "none" if complete
            else "unverified"
        ),
        "source": mapping.get("source") or "식약처 DUR 성분정보 API",
        "as_of": mapping.get("retrieved_at") or "수집일 미확인",
        "message": (
            "지원 범위에서 DUR 금기 관계가 발견되었습니다."
            if relations else
            "지원 범위에서 금기 관계를 발견하지 못했습니다. "
            "전체 DUR 검사는 완료되지 않았습니다."
        ),
    }


def check_selected_with_api(selected):
    """웹 라우터에서 호출하는 동기 검사 함수."""
    mapping = load_dur_mapping()
    drugs, metadata = fetch_selected_drugs(selected)

    return evaluate_api_mapping(
        selected, drugs, metadata, mapping
    )
