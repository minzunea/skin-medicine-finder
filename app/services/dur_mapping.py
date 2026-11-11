"""공식 DUR 성분정보 API의 M 원료코드와 D 성분코드 매핑."""

import json
import re
from collections import defaultdict
from pathlib import Path

RAW_PATH = Path("data/dur/dur_api_raw.json")
OUTPUT_PATH = Path("data/dur/dur_mapping.json")

M_CODE_PATTERN = re.compile(r"\[(M\d+)\]")
IDENTIFIER_PATTERN = re.compile(r"\[([A-Z]\d+)\]")


def extract_identifiers(value):
    """ORI에 기록된 모든 식별자를 유형별로 보존한다."""
    if not isinstance(value, str):
        return []

    return IDENTIFIER_PATTERN.findall(value)


def extract_m_codes(value):
    """ORI 필드에서 공통 원료코드(M...)만 추출한다."""
    if not isinstance(value, str):
        return set()
    return set(M_CODE_PATTERN.findall(value))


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
    rules = []
    skipped = []
    compound = []

    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"{index}번째 DUR 항목 형식 오류")

        # API 응답의 {"item": {...}} 중첩 구조 해제
        if "item" in row:
            row = row["item"]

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
        # 실제 운영 전 DEL_YN의 전체 값과 의미를 검증해야 한다.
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

        if (
            not left_d.startswith("D")
            or not right_d.startswith("D")
            or not left_m
            or not right_m
        ):
            skipped.append({
                "row": index,
                "reason": "DUR 코드 또는 M 원료코드 미확인",
                "left_dur_code": left_d,
                "right_dur_code": right_d,
                "left_identifiers": extract_identifiers(row.get("ORI")),
                "right_identifiers": extract_identifiers(
                    row.get("MIXTURE_ORI")
                ),
            })
            continue

        left_mix_type = str(row.get("MIX_TYPE") or "").strip()
        right_mix_type = str(row.get("MIXTURE_MIX_TYPE") or "").strip()

        # 복합 조건 규칙은 단일 규칙으로 오인하지 않도록
        # 유형/구성성분/금기 원문을 모두 보존한다.
        if has_compound_condition(row):
            compound.append({
                "row": index,
                "left_dur_code": left_d,
                "right_dur_code": right_d,
                "left_m_codes": sorted(left_m),
                "right_m_codes": sorted(right_m),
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

    print("DUR 매핑 자료 생성 완료")
    print("원본 항목:", result["source_total_count"])
    print("M 코드 수:", len(result["m_to_d"]))
    print("단일 성분 규칙:", len(result["rules"]))
    print("복합 조건 보류:", len(result["compound_rules"]))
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
