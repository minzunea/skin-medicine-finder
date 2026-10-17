
"""공통 M 원료코드와 공식 DUR API 단일성분 규칙 비교."""

import json
import os
from collections import defaultdict
from pathlib import Path

from app.services.ingredient_data import fetch_selected_drugs


class DURMappingUnavailable(Exception):
    pass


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

    if not data["rules"]:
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

    return data


def evaluate_api_mapping(selected, drugs, metadata, mapping):
    """지원하는 단일 DUR 규칙을 품목별 M 코드와 직접 비교한다."""

    issues = []
    medicines = []
    per_m_code = defaultdict(list)

    for item_seq in selected:
        drug = drugs.get(item_seq)

        if drug is None:
            medicines.append({
                "item_seq": item_seq,
                "name": item_seq,
                "ingredients": [],
            })
            issues.append(
                f"품목 {item_seq}: 성분 조회 결과 없음"
            )
            continue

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

    if mapping["compound_rules"]:
        issues.append(
            f"복합 조건 DUR 규칙 "
            f"{len(mapping['compound_rules'])}건은 미지원입니다."
        )

    unmapped_count = sum(
        1
        for row in mapping["skipped_rows"]
        if row.get("reason") == "DUR 코드 또는 M 원료코드 미확인"
    )

    deleted_count = sum(
        1
        for row in mapping["skipped_rows"]
        if row.get("value") == "삭제"
    )

    if unmapped_count:
        issues.append(
            f"원료코드 매핑 미지원 DUR 규칙 "
            f"{unmapped_count}건은 검사에서 제외되었습니다."
        )

    # 삭제된 규칙은 검사 미완료 사유가 아니라 별도 정보로 관리

    if not mapping["mapping_complete"]:
        issues.append(
            "전체 DUR 성분 매핑 및 관계 조회 완전성은 확인되지 않았습니다."
        )

    # 단일 성분 규칙의 양쪽 원료코드를 직접 비교한다.
    findings = {}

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
                # 같은 약품 안의 두 성분은 이 단계의
                # 서로 다른 품목 간 병용금기로 확정하지 않는다.
                if left["item_seq"] == right["item_seq"]:
                    continue

                pair_key = tuple(sorted((
                    left["item_seq"],
                    right["item_seq"],
                )))

                matched_pairs[pair_key] = [
                    {
                        "item_seq": seq,
                        "name": drugs[seq].name,
                    }
                    for seq in pair_key
                ]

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
            code_pair,
            rule.get("reason") or "",
            rule.get("conditions") or "",
            rule.get("notification_date") or "",
        )

        if key not in findings:
            findings[key] = {
                "codes": code_pair,
                "ingredient_names": [
                    code_names[code] for code in code_pair
                ],
                "reason": rule.get("reason") or "상세 사유 없음",
                "conditions": rule.get("conditions") or "별도 조건 미기재",
                "source": rule.get("source") or mapping.get("source"),
                "as_of": rule.get("notification_date") or "고시일 미확인",
                "drug_pairs": {},
                "condition_scope": (
                    "단일 성분 규칙의 코드 일치로 발견한 관계입니다. "
                    "실제 복용량과 환자별 적용 조건은 판정하지 않습니다."
                ),
            }

        findings[key]["drug_pairs"].update(matched_pairs)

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
    ))

    complete = not issues

    return {
        "items": selected,
        "medicines": medicines,
        "relations": relations,
        "found": bool(relations),
        "complete": complete,
        "issues": list(dict.fromkeys(issues)),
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
