"""2025 식약처 DUR 병용금기 품목 CSV -> 보수적 JSON 스냅샷.

Usage:
  python scripts/build_dur_snapshot.py --input "...csv" --output data/dur/dur_snapshot.json

주의: 이 CSV는 전체 허가품목 성분 원장이 아니다. 따라서 모든 품목/성분의 완전성은
미확인 상태로 유지하며, 함량/기준단위를 추측하지 않는다.
"""
import argparse
import csv
import json
import os
import re
import tempfile
from collections import Counter
from pathlib import Path

REQUIRED = {
    "ITEM_SEQ", "ITEM_NAME", "INGR_CODE", "INGR_KOR_NAME",
    "MIX_INGR", "MIXTURE_INGR_CODE", "MIXTURE_INGR_KOR_NAME",
    "NOTIFICATION_DATE", "REMARK", "TYPE_NAME",
}
EXTRA_INGREDIENT_RE = re.compile(r"\[(D\d+)\]\s*([^\[]*)")
SOURCE_LABEL = "식품의약품안전처 DUR품목 누적데이터(병용금기)(2025년).csv"


def read_rows(path):
    for encoding in ("cp949", "utf-8-sig"):
        try:
            with path.open("r", encoding=encoding, newline="") as handle:
                reader = csv.DictReader(handle)
                if not REQUIRED.issubset(reader.fieldnames or []):
                    raise ValueError(f"필수 컬럼 누락: {sorted(REQUIRED - set(reader.fieldnames or []))}")
                return list(reader)
        except UnicodeDecodeError:
            continue
    raise ValueError("CSV 인코딩을 읽지 못했습니다(CP949/UTF-8).")


def build(rows):
    products = {}
    rules = {}
    counters = Counter()
    for line, row in enumerate(rows, start=2):
        if row["TYPE_NAME"].strip() != "병용금기":
            raise ValueError(f"{line}행: 병용금기가 아닌 행이 포함되었습니다.")
        seq = row["ITEM_SEQ"].strip()
        a, b = row["INGR_CODE"].strip(), row["MIXTURE_INGR_CODE"].strip()
        if not seq.isascii() or not seq.isdigit() or not a or not b:
            raise ValueError(f"{line}행: 필수 품목/성분 식별자가 잘못되었습니다.")
        name = row["ITEM_NAME"].strip()
        if not name:
            raise ValueError(f"{line}행: 품목명이 없습니다.")
        prod = products.setdefault(seq, {"name": name, "ingredients": [], "ingredients_complete": False})
        if prod["name"] != name:
            counters["name_conflicts"] += 1
        seen = {x["code"] for x in prod["ingredients"]}
        candidates = [(a, row["INGR_KOR_NAME"].strip() or a)]
        for code, desc in EXTRA_INGREDIENT_RE.findall(row["MIX_INGR"] or ""):
            # 원문 형식이 '[D...]영문(한글)'이므로 명칭은 원문을 보존한다.
            candidates.append((code, desc.strip() or code))
        for code, ingname in candidates:
            if code not in seen:
                prod["ingredients"].append({"code": code, "name": ingname,
                                            "amount": None, "unit": None, "basis": None})
                seen.add(code)
        # 이 CSV의 해당 품목 행에서 상대 성분이 나왔다고 해당 성분이 이 품목에
        # 포함되었다는 뜻은 아니다. MIXTURE_INGR_CODE를 품목 성분에 추가하면 안 됨.
        pair = tuple(sorted((a, b)))
        condition = row["REMARK"].strip()
        notice = row["NOTIFICATION_DATE"].strip()
        key = (pair, condition, notice)
        if key not in rules:
            rules[key] = {
                "left_code": pair[0], "right_code": pair[1],
                "reason": "식약처 DUR 병용금기 관계에 수록됨 (개별 금기 사유는 자료에 없음)",
                "conditions": condition or "원천 비고 없음 (적용 조건 확인 필요)",
                "source": SOURCE_LABEL,
                "as_of": f"고시일 {notice}" if notice else "고시일 미확인",
            }
        counters["rows"] += 1
    if not products or not rules:
        raise ValueError("변환할 유효한 DUR 자료가 없습니다.")
    for p in products.values():
        p["ingredients"].sort(key=lambda ing: ing["code"])
    snapshot = {
        "source": SOURCE_LABEL,
        "as_of": "2025년 파일 (정확한 추출 기준일 미확인)",
        "mapping_complete": False,
        "covered_codes": [],
        "products": dict(sorted(products.items())),
        "rules": [rules[k] for k in sorted(rules)],
        "import_notes": [
            "품목 성분 목록은 병용금기 품목 행에 나타난 INGR_CODE/MIX_INGR에서만 추출했으며 완전하지 않을 수 있음",
            "MIXTURE_INGR_CODE는 상대 성분이며 해당 ITEM_SEQ 제품 성분에 추가하지 않음",
            "함량/단위/기준단위는 원본 자료에 없으므로 null",
            "고시일은 행별 규정 날짜이며 2025년 자료의 추출일을 뜻하지 않음",
            "원본 REMARK가 비어 있으면 적용 조건 미확인으로 표시",
            "자료의 특정 품목/제형 조건이 성분쌍 전체에 동일하게 적용된다고 단정할 수 없음",
            "covered_codes 비움: 금기 관계 전체성과 음성 판정의 완전성이 입증되지 않음",
        ],
    }
    stats = {"rows": counters["rows"], "products": len(products),
             "distinct_pairs": len({tuple(sorted((r["left_code"], r["right_code"]))) for r in rules.values()}),
             "rules_with_conditions_and_dates": len(rules),
             "name_conflicts": counters["name_conflicts"],
             "products_with_multiple_observed_ingredients": sum(len(p["ingredients"]) > 1 for p in products.values())}
    return snapshot, stats


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    snapshot, stats = build(read_rows(args.input))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    # 완성된 임시 파일을 원자적으로 교체해 불완전한 JSON 게시를 피함.
    fd, temp = tempfile.mkstemp(prefix=".dur_", suffix=".json", dir=args.output.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(snapshot, out, ensure_ascii=False, indent=2)
            out.write("\n")
        os.replace(temp, args.output)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    print(json.dumps({"output": str(args.output), **stats, "mapping_complete": False,
                      "covered_codes": 0}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
