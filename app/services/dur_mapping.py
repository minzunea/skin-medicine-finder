"""공식 DUR 성분정보 API의 M 원료코드와 D 성분코드 매핑."""

import json
import re
from collections import defaultdict
from pathlib import Path

RAW_PATH = Path("data/dur/dur_api_raw.json")
OUTPUT_PATH = Path("data/dur/dur_mapping.json")

M_CODE_PATTERN = re.compile(r"\[(M\d+)\]")
IDENTIFIER_PATTERN = re.compile(r"\[([A-Z]\d+)\]")
# Keep unnamed tokens so the builder can reject an incomplete source rule.
IDENTIFIER_ENTRY_PATTERN = re.compile(r"\[([A-Z]\d+)\]\s*([^/\[\]]*)")
DUR_COMPONENT_PATTERN = re.compile(r"\[(D\d+)\]\s*([^/\[\]]*)")

# DUR API의 실제 규칙 행에서 확인된 한글 표기 차이만 명시적으로 정규화한다.
# 염/에스터 형태를 일반적으로 제거하거나 추정하는 규칙은 두지 않는다.
INGREDIENT_NAME_ALIASES = {
    "소포스부비어": "소포스부비르",
    "요오딕사놀": "이오딕사놀",
    "아이오딕사놀": "이오딕사놀",
    "이오딕산올": "이오딕사놀",
    "이오버솔": "이오베르솔",
    "에치닐에스트라디올": "에티닐에스트라디올",
    "이베사탄": "이르베사르탄",
    "이르베사탄": "이르베사르탄",
    "올메사탄메독소밀": "올메사르탄",
    "올메사르탄메독소밀": "올메사르탄",
    "올메사탄실렉세틸": "올메사르탄",
    "로자탄칼륨": "로사르탄",
    "로사르탄칼륨": "로사르탄",
    "포타슘로사탄": "로사르탄",
    "로자르탄칼륨": "로사르탄",
}


def extract_identifiers(value):
    """ORI에 기록된 모든 식별자를 유형별로 보존한다."""
    if not isinstance(value, str):
        return []

    return IDENTIFIER_PATTERN.findall(value)


def extract_m_codes(value):
    """ORI 필드에서 공통 M 원료코드만 추출한다."""
    if not isinstance(value, str):
        return set()
    return set(M_CODE_PATTERN.findall(value))


def extract_identifier_entries(value):
    """ORI에서 식별자와 바로 뒤의 원료명 표기를 함께 추출한다."""
    if not isinstance(value, str):
        return []

    entries = []
    for match in IDENTIFIER_ENTRY_PATTERN.finditer(value):
        code = match.group(1).strip()
        name = re.sub(r"\s+", " ", match.group(2)).strip()
        entries.append({"code": code, "name": name})
    return entries


def _normalize_ingredient_name(value):
    """공백·구두점 차이만 제거한다."""
    return re.sub(
        r"[^0-9a-z가-힣]",
        "",
        str(value or "").casefold(),
    )


def _canonical_ingredient_name(value):
    normalized = _normalize_ingredient_name(value)
    return INGREDIENT_NAME_ALIASES.get(normalized, normalized)


def _build_single_identifier_d_map(rows):
    """단일 DUR 성분 행에서 M 코드와 D 코드의 직접 관계를 수집한다."""
    identifier_to_d = defaultdict(set)

    for packed_row in rows:
        if not isinstance(packed_row, dict):
            continue
        row = packed_row.get("item", packed_row)
        if not isinstance(row, dict):
            continue
        if row.get("TYPE_NAME") != "병용금기" or row.get("DEL_YN") != "정상":
            continue

        sides = (
            (
                row.get("INGR_CODE"),
                row.get("MIX_TYPE"),
                row.get("ORI"),
            ),
            (
                row.get("MIXTURE_INGR_CODE"),
                row.get("MIXTURE_MIX_TYPE"),
                row.get("MIXTURE_ORI"),
            ),
        )
        for dur_code, mix_type, ori_value in sides:
            dur_code = str(dur_code or "").strip()
            if mix_type != "단일" or not dur_code.startswith("D"):
                continue
            for m_code in extract_m_codes(ori_value):
                identifier_to_d[m_code].add(dur_code)

    return identifier_to_d


def _extract_dur_components(value):
    """MIX 계열 필드에서 D 코드와 표시명을 추출한다."""
    if not isinstance(value, str):
        return []

    components = []
    for match in DUR_COMPONENT_PATTERN.finditer(value):
        code = match.group(1).strip()
        label = re.sub(r"\s+", " ", match.group(2)).strip()

        # MIX 표기는 영문명(한글명) 형태가 많아 괄호 안 한글명을 우선 쓴다.
        korean = re.search(r"\(([^()]*)\)\s*$", label)
        name = korean.group(1).strip() if korean else label

        components.append({"dur_code": code, "name": name})
    return components


def _match_component_name(ingredient_name, components):
    """ORI 명칭이 DUR 구성성분명에 유일하게 연결되는지 확인한다."""
    ingredient = _canonical_ingredient_name(ingredient_name)
    if len(ingredient) < 2:
        return None, "원료명 표기가 너무 짧아 구성성분을 판별할 수 없습니다."

    normalized_components = [
        (
            _canonical_ingredient_name(component["name"]),
            component["dur_code"],
        )
        for component in components
    ]

    # Exact normalized name must win over substring matches. Otherwise a base
    # ingredient such as "에르고타민" can be swallowed by a longer component
    # name such as "에르고타민타르타르산염".
    exact_codes = sorted({
        code
        for component_name, code in normalized_components
        if component_name == ingredient
    })
    if len(exact_codes) == 1:
        return exact_codes[0], None
    if len(exact_codes) > 1:
        return None, (
            f"ORI 원료명 '{ingredient_name}'이 여러 DUR 구성성분명과 정확히 일치합니다."
        )

    matches = []
    for component_name, code in normalized_components:
        if len(component_name) < 2:
            continue
        if component_name in ingredient or ingredient in component_name:
            matches.append((len(component_name), code))

    if not matches:
        return None, (
            f"ORI 원료명 '{ingredient_name}'을 DUR 구성성분명과 연결하지 못했습니다."
        )

    # Exact match가 없을 때만 유일하게 가장 구체적인 부분 일치를 허용한다.
    longest = max(length for length, _ in matches)
    best_codes = sorted({
        code for length, code in matches if length == longest
    })
    if len(best_codes) != 1:
        return None, (
            f"ORI 원료명 '{ingredient_name}'이 여러 DUR 구성성분명과 모호하게 일치합니다."
        )

    return best_codes[0], None


def build_compound_components(
    dur_code,
    dur_name,
    mix_type,
    mix_value,
    ori_value,
    identifier_to_d=None,
):
    """ORI의 원료 식별자를 기본 DUR 성분과 추가 구성성분으로 분리한다.

    단일 성분 DUR 행에서 확인된 M-D 직접 관계를 우선 사용하고,
    관계가 없을 때만 명시적 표기 별칭 및 보수적 이름 매칭을 사용한다.
    """
    dur_code = str(dur_code or "").strip()
    mix_type = str(mix_type or "").strip()
    mix_value = str(mix_value or "").strip()

    if not dur_code.startswith("D") or not str(dur_name or "").strip():
        return [], False, "기본 DUR 성분코드 또는 성분명이 없습니다."

    components = [{
        "dur_code": dur_code,
        "name": str(dur_name).strip(),
        "ingredient_codes": [],
    }]

    if mix_type == "단일":
        if mix_value:
            return [], False, (
                "단일 유형인데 복합제 구성 필드가 비어 있지 않습니다."
            )
    elif mix_type == "복합":
        extra_components = _extract_dur_components(mix_value)
        if not extra_components:
            return [], False, (
                "복합 유형이지만 추가 구성성분 D 코드와 명칭을 해석하지 못했습니다."
            )
        for extra in extra_components:
            if not extra["name"]:
                return [], False, (
                    f"추가 구성성분 {extra['dur_code']}의 명칭이 없습니다."
                )
            if extra["dur_code"] == dur_code:
                return [], False, (
                    "기본 DUR 성분과 추가 구성성분 코드가 중복됩니다."
                )
            if any(
                component["dur_code"] == extra["dur_code"]
                for component in components
            ):
                continue
            components.append({
                **extra,
                "ingredient_codes": [],
            })
    else:
        return [], False, (
            "단일/복합 유형 정보가 없거나 예상한 값이 아닙니다."
        )

    entries = extract_identifier_entries(ori_value)
    if not entries:
        return [], False, "ORI에서 원료 식별자와 명칭을 추출하지 못했습니다."

    unmatched = []
    identifier_to_d = identifier_to_d or {}
    component_codes = {component["dur_code"] for component in components}

    for entry in entries:
        if not entry["name"]:
            unmatched.append(
                f"ORI 원료 식별자 '{entry['code']}'의 명칭이 없습니다."
            )
            continue
        matched_code = None
        issue = None
        known_codes = (
            identifier_to_d.get(entry["code"], set())
            if re.fullmatch(r"M\d+", entry["code"])
            else set()
        )

        if known_codes:
            candidates = set(known_codes) & component_codes
            if len(candidates) == 1:
                matched_code = next(iter(candidates))
            elif len(candidates) > 1:
                issue = (
                    f"ORI 식별자 '{entry['code']}'가 여러 DUR 구성성분에 연결됩니다."
                )
            else:
                issue = (
                    f"ORI 식별자 '{entry['code']}'의 단일 성분 매핑이 "
                    "현재 규칙의 구성성분과 일치하지 않습니다."
                )
        else:
            matched_code, issue = _match_component_name(
                entry["name"], components
            )

        if issue:
            unmatched.append(issue)
            continue

        component = next(
            c for c in components if c["dur_code"] == matched_code
        )
        component["ingredient_codes"].append(entry["code"])

    missing_components = [
        component["dur_code"]
        for component in components
        if not component["ingredient_codes"]
    ]

    if unmatched:
        return components, False, " ".join(unmatched)
    if missing_components:
        return components, False, (
            "구성성분에 대응하는 ORI 원료 식별자가 없습니다: "
            + ", ".join(missing_components)
        )

    for component in components:
        all_codes = sorted(set(component["ingredient_codes"]))
        component["ingredient_codes"] = all_codes
        component["m_codes"] = [
            code for code in all_codes if re.fullmatch(r"M\d+", code)
        ]
        component["other_identifiers"] = [
            code for code in all_codes if not re.fullmatch(r"M\d+", code)
        ]

    missing_m_components = [
        component["dur_code"]
        for component in components
        if not component["m_codes"]
    ]
    if missing_m_components:
        return components, False, (
            "제품 성분 API에서 대조할 M 원료코드가 없는 구성성분: "
            + ", ".join(missing_m_components)
        )

    return components, True, None


def has_compound_condition(row):
    """복합 성분 조건을 단일 성분 규칙과 구분한다."""
    return (
        str(row.get("MIX_TYPE") or "").strip() != "단일"
        or str(row.get("MIXTURE_MIX_TYPE") or "").strip() != "단일"
        or bool(str(row.get("MIX") or "").strip())
        or bool(str(row.get("MIXTURE_MIX") or "").strip())
    )


def build_mapping(raw):
    if not isinstance(raw, dict) or not isinstance(raw.get("items"), list):
        raise ValueError("DUR API 저장 파일의 형식이 올바르지 않습니다.")

    rows = raw["items"]

    if raw.get("total_count") != len(rows):
        raise ValueError("DUR API 총건수와 저장된 건수가 다릅니다.")

    mapping = defaultdict(set)
    single_identifier_d_map = _build_single_identifier_d_map(rows)
    rules = []
    skipped = []
    compound = []

    for index, packed_row in enumerate(rows):
        if not isinstance(packed_row, dict):
            raise ValueError(f"{index}번째 DUR 항목 형식 오류")

        # API 응답의 {"item": {...}} 중첩 구조 해제
        row = packed_row.get("item", packed_row)

        if not isinstance(row, dict):
            raise ValueError(
                f"{index}번째 DUR item 내부 형식 오류"
            )

        if row.get("TYPE_NAME") != "병용금기":
            skipped.append({
                "row": index,
                "reason": "병용금기 외 자료"
            })
            continue

        # 현재 정상 상태만 검사 후보에 포함한다.
        if row.get("DEL_YN") != "정상":
            skipped.append({
                "row": index,
                "reason": "삭제/상태 미확인",
                "value": row.get("DEL_YN")
            })
            continue

        left_d = str(row.get("INGR_CODE") or "").strip()
        right_d = str(row.get("MIXTURE_INGR_CODE") or "").strip()

        left_m = extract_m_codes(row.get("ORI"))
        right_m = extract_m_codes(row.get("MIXTURE_ORI"))
        left_identifiers = extract_identifiers(row.get("ORI"))
        right_identifiers = extract_identifiers(row.get("MIXTURE_ORI"))

        if not left_d.startswith("D") or not right_d.startswith("D"):
            skipped.append({
                "row": index,
                "reason": "DUR 성분코드 미확인",
                "left_dur_code": left_d,
                "right_dur_code": right_d,
                "left_identifiers": left_identifiers,
                "right_identifiers": right_identifiers,
            })
            continue

        left_mix_type = str(row.get("MIX_TYPE") or "").strip()
        right_mix_type = str(row.get("MIXTURE_MIX_TYPE") or "").strip()
        is_compound = has_compound_condition(row)

        if is_compound and (not left_identifiers or not right_identifiers):
            skipped.append({
                "row": index,
                "reason": "복합 DUR 구성성분 식별자 미확인",
                "left_dur_code": left_d,
                "right_dur_code": right_d,
                "left_identifiers": left_identifiers,
                "right_identifiers": right_identifiers,
            })
            continue

        if not is_compound and (not left_m or not right_m):
            skipped.append({
                "row": index,
                "reason": "DUR 코드 또는 M 원료코드 미확인",
                "left_dur_code": left_d,
                "right_dur_code": right_d,
                "left_identifiers": left_identifiers,
                "right_identifiers": right_identifiers,
            })
            continue

        # 복합 조건 규칙은 ORI 원료명으로 DUR 구성성분별 코드를 분리한다.
        if is_compound:
            left_components, left_complete, left_issue = (
                build_compound_components(
                    left_d,
                    row.get("INGR_KOR_NAME"),
                    left_mix_type,
                    row.get("MIX"),
                    row.get("ORI"),
                    single_identifier_d_map,
                )
            )
            right_components, right_complete, right_issue = (
                build_compound_components(
                    right_d,
                    row.get("MIXTURE_INGR_KOR_NAME"),
                    right_mix_type,
                    row.get("MIXTURE_MIX"),
                    row.get("MIXTURE_ORI"),
                    single_identifier_d_map,
                )
            )

            compound.append({
                "row": index,
                "left_dur_code": left_d,
                "right_dur_code": right_d,
                "left_m_codes": sorted(left_m),
                "right_m_codes": sorted(right_m),
                "left_ingredient_codes": left_identifiers,
                "right_ingredient_codes": right_identifiers,
                "left_components": left_components,
                "right_components": right_components,
                "left_component_mapping_complete": left_complete,
                "right_component_mapping_complete": right_complete,
                "left_component_mapping_issue": left_issue,
                "right_component_mapping_issue": right_issue,
                "left_mix_type": left_mix_type,
                "right_mix_type": right_mix_type,
                "left_name": row.get("INGR_KOR_NAME") or "",
                "right_name": row.get("MIXTURE_INGR_KOR_NAME") or "",
                "reason": row.get("PROHBT_CONTENT") or "",
                "conditions": row.get("REMARK") or "",
                "notification_date": row.get("NOTIFICATION_DATE") or "",
                "source": raw.get("source") or "식약처 DUR 성분정보 API",
                "mix": row.get("MIX") or "",
                "mixture_mix": row.get("MIXTURE_MIX") or "",
            })
            continue

        for m_code in left_m:
            mapping[m_code].add(left_d)

        for m_code in right_m:
            mapping[m_code].add(right_d)

        rules.append({
            "left_dur_code": left_d,
            "right_dur_code": right_d,
            "left_m_codes": sorted(left_m),
            "right_m_codes": sorted(right_m),
            "left_name": row.get("INGR_KOR_NAME") or "",
            "right_name": row.get("MIXTURE_INGR_KOR_NAME") or "",
            "reason": row.get("PROHBT_CONTENT") or "",
            "conditions": row.get("REMARK") or "",
            "notification_date": row.get("NOTIFICATION_DATE") or "",
            "source": raw.get("source") or "식약처 DUR 성분정보 API",
        })

    ambiguous = {
        code: sorted(d_codes)
        for code, d_codes in mapping.items()
        if len(d_codes) > 1
    }

    result = {
        "source": raw.get("source"),
        "retrieved_at": raw.get("retrieved_at"),
        "source_total_count": len(rows),
        "m_to_d": {
            code: sorted(codes)
            for code, codes in sorted(mapping.items())
        },
        "rules": rules,
        "compound_rules": compound,
        "skipped_rows": skipped,
        "ambiguous_mappings": ambiguous,
        "mapping_complete": False,
    }
    if not rules and not compound:
        raise ValueError(
            "DUR 규칙을 한 건도 변환하지 못했습니다. "
            "API 응답 구조와 제외 사유를 확인해 주세요."
        )
    return result


def main():
    if not RAW_PATH.is_file():
        raise FileNotFoundError(
            f"DUR API 자료가 없습니다: {RAW_PATH}"
        )

    raw = json.loads(RAW_PATH.read_text(encoding="utf-8"))
    result = build_mapping(raw)

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    left_ok = sum(
        bool(rule.get("left_component_mapping_complete"))
        for rule in result["compound_rules"]
    )
    right_ok = sum(
        bool(rule.get("right_component_mapping_complete"))
        for rule in result["compound_rules"]
    )
    both_ok = sum(
        bool(rule.get("left_component_mapping_complete"))
        and bool(rule.get("right_component_mapping_complete"))
        for rule in result["compound_rules"]
    )

    print("DUR 매핑 자료 생성 완료")
    print("원본 항목:", result["source_total_count"])
    print("M 코드 수:", len(result["m_to_d"]))
    print("단일 성분 규칙:", len(result["rules"]))
    print("복합 조건 규칙:", len(result["compound_rules"]))
    print("복합 왼쪽 구성요소 매핑:", left_ok)
    print("복합 오른쪽 구성요소 매핑:", right_ok)
    print("복합 양쪽 매핑 완료:", both_ok)
    print("복합 미해결:", len(result["compound_rules"]) - both_ok)
    print("미사용/미확인 항목:", len(result["skipped_rows"]))
    print("다중 D 코드 매핑:", len(result["ambiguous_mappings"]))

    for code in ("M040353", "M083734", "M089710", "M223183"):
        print(
            f"{code} ->",
            result["m_to_d"].get(code, "매핑 없음")
        )

    print("저장 위치:", OUTPUT_PATH)


if __name__ == "__main__":
    main()
