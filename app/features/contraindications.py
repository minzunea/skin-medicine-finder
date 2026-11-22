"""병용금기 검사: 반복 item_seq -> 성분 집합 -> DUR 관계.

데이터 어댑터: app.services.dur_data (동봉). 검증된 자료를 적재하기 전에는
검사 완료/금기 없음으로 표현하지 않는다.
"""
from collections import defaultdict

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from app.schemas import MAX_SELECTED_ITEMS, MIN_COMPARE_ITEMS
from app.services.selection import selected_items, selection_url
from app.services.dur_data import DataUnavailable, load_snapshot
from app.views import templates

from app.services.dur_api_check import (
    DURMappingUnavailable,
    check_selected_with_api,
)
router = APIRouter(prefix="/compare/contraindications")


def _check_item_seqs(values):
    values = list(dict.fromkeys(v.strip() for v in values if isinstance(v, str) and v.strip()))
    if not MIN_COMPARE_ITEMS <= len(values) <= MAX_SELECTED_ITEMS:
        raise ValueError(f"서로 다른 약을 {MIN_COMPARE_ITEMS}~{MAX_SELECTED_ITEMS}개 선택해 주세요.")
    if any(not v.isascii() or not v.isdigit() or len(v) > 30 for v in values):
        raise ValueError("품목기준코드(item_seq)는 숫자 문자열이어야 합니다.")
    return values


def evaluate(selected, snapshot):
    """자료 전체성 검증과 별개로 확인 가능한 금기 관계는 계속 탐지한다.

    snapshot.products: item_seq -> {name, ingredients: [{code,name,amount,unit,basis}]}
    snapshot.rules: [{left_code,right_code,reason,conditions,source,as_of}]
    snapshot.covered_codes: 금기 관계 유무를 완전 조회한 성분코드의 목록
    snapshot.mapping_complete: 원천의 코드 매핑/자료 수집 완결 여부
    """
    issues = []
    dosage_limitations = []
    per_code = defaultdict(list)
    medicines = []
    for item_seq in selected:
        product = snapshot.products.get(item_seq)
        if product is None:
            issues.append(f"품목 {item_seq}: 성분 자료 또는 품목 매핑 미확인")
            medicines.append({"item_seq": item_seq, "name": item_seq, "ingredients": []})
            continue
        ingredients = product.get("ingredients", [])
        medicines.append({"item_seq": item_seq, "name": product.get("name") or item_seq,
                          "ingredients": ingredients})
        if not ingredients:
            issues.append(f"품목 {item_seq}: 성분 목록 미확인")
        if product.get("ingredients_complete") is False:
            issues.append(f"품목 {item_seq}: 병용금기 품목 CSV만으로는 전체 유효성분 목록 완전성을 확인할 수 없습니다.")
        for ing in ingredients:
            code = str(ing.get("code") or "").strip()
            if not code:
                issues.append(f"품목 {item_seq}: 성분코드 매핑 누락")
                continue
            if ing.get("amount") is None or not ing.get("unit") or not ing.get("basis"):
                # 금기 관계 탐지는 계속 수행하며 함량 기반 적용 조건은 확정하지 않는다.
                dosage_limitations.append(f"품목 {item_seq} 성분 {code}: 함량/단위/기준단위 미확인 (용량 조건 판정 불가)")
            per_code[code].append({"item_seq": item_seq,
                                   "drug_name": product.get("name") or item_seq,
                                   "code": code, "name": ing.get("name") or code,
                                   "amount": ing.get("amount"), "unit": ing.get("unit"),
                                   "basis": ing.get("basis")})

    if not snapshot.mapping_complete:
        issues.append("DUR 원천의 성분코드 매핑 또는 자료 적재 범위가 미완료입니다.")
    for code in sorted(per_code):
        if code not in snapshot.covered_codes:
            issues.append(f"성분 {code}: DUR 관계 조회 범위 미확인")

    findings = {}
    for rule in snapshot.rules:
        a, b = str(rule["left_code"]), str(rule["right_code"])
        if a not in per_code or b not in per_code:
            continue
        product_pairs = set()
        for left in per_code[a]:
            for right in per_code[b]:
                if left["item_seq"] != right["item_seq"]:
                    product_pairs.add(tuple(sorted((left["item_seq"], right["item_seq"]))))
        if not product_pairs:
            continue
        pair = tuple(sorted((a, b)))
        # 같은 금기쌍이라도 적용 조건이나 근거가 달라지면 별도 기록
        key = (pair, rule.get("reason", ""), rule.get("conditions", ""),
               rule.get("source", ""), rule.get("as_of", ""))
        if key not in findings:
            findings[key] = {"codes": pair,
                             "ingredient_names": [per_code[c][0]["name"] for c in pair],
                             "reason": rule.get("reason") or "원천에 상세 사유 없음",
                             "conditions": rule.get("conditions") or "원천에 별도 조건 없음",
                             "source": rule.get("source") or snapshot.source,
                             "as_of": rule.get("as_of") or snapshot.as_of,
                             "drug_pairs": set(),
                             "condition_scope": "적용 조건은 원문을 표시하며 실제 투여량/횟수 조건은 판정하지 않습니다."}
        findings[key]["drug_pairs"].update(product_pairs)

    relations = []
    for found in findings.values():
        found["drug_pairs"] = [
            [{"item_seq": seq, "name": next((m["name"] for m in medicines if m["item_seq"] == seq), seq)}
             for seq in pair]
            for pair in sorted(found["drug_pairs"])
        ]
        relations.append(found)
    relations.sort(key=lambda r: (r["codes"], r["reason"], r["conditions"]))
    complete = not issues
    return {"items": selected, "medicines": medicines, "relations": relations,
            "found": bool(relations), "complete": complete, "issues": list(dict.fromkeys(issues)),
            "dosage_limitations": list(dict.fromkeys(dosage_limitations)),
            "status": "found" if relations else ("none" if complete else "unverified"),
            "source": snapshot.source, "as_of": snapshot.as_of,
            "message": ("금기 관계가 발견되었습니다." if relations else
                        "조회한 DUR 자료에서 병용금기 관계가 발견되지 않았습니다. 안전하다는 의미는 아닙니다."
                        if complete else "자료 또는 매핑 미확인으로 병용금기를 판정할 수 없습니다.")}


def _error_result(items, message):
    return {"items": items, "medicines": [], "relations": [], "found": False,
            "complete": False, "issues": [message], "dosage_limitations": [], "status": "error", "source": "미확인",
            "as_of": "미확인", "message": "병용금기 검사를 완료하지 못했습니다."}


@router.get("", response_class=HTMLResponse)
async def show_form(request: Request):
    selected = selected_items(request)
    result = None

    if "check" in request.query_params:
        try:
            checked = _check_item_seqs(selected)
        except ValueError as exc:
            result = _error_result(selected, str(exc))
        else:
            try:
                result = await run_in_threadpool(
                    check_selected_with_api, checked
                )
            except (
                DURMappingUnavailable,
                DataUnavailable,
                OSError,
                ValueError,
            ) as exc:
                result = _error_result(checked, str(exc))

    check_url = selection_url(
        "/compare/contraindications", selected
    )
    check_url += ("&" if selected else "?") + "check=1"

    return templates.TemplateResponse(
        request=request,
        name="contraindications_page.html",
        context={
            "active": "compare",
            "title": "병용금기 검사",
            "description": "선택한 약품의 병용금기 관계를 확인합니다.",
            "selected": selected,
            "result": result,
            "check_url": check_url,
            "compare_url": selection_url("/compare", selected),
            "search_url": selection_url("/", selected),
            "min_items": MIN_COMPARE_ITEMS,
            "max_items": MAX_SELECTED_ITEMS,
        },
    )


@router.post("", response_class=HTMLResponse)
async def check_contraindications(request: Request):
    form = await request.form()
    incoming = form.getlist("item_seq")

    try:
        selected = _check_item_seqs(incoming)
    except ValueError as exc:
        selected = [
            v for v in incoming if isinstance(v, str)
        ][:MAX_SELECTED_ITEMS]
        result = _error_result(selected, str(exc))
    else:
        try:
            result = await run_in_threadpool(
                check_selected_with_api, selected
            )
        except (DURMappingUnavailable, DataUnavailable, OSError, ValueError) as exc:
            result = _error_result(selected, str(exc))

    return templates.TemplateResponse(
        request=request,
        name="compare/dur_result.html" if form.get("fragment") == "1" else "compare/contraindications.html",
        context={"result": result},
    )


