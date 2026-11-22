"""선택한 품목의 허가 상세·주성분을 실시간 조회한다."""
from datetime import date
from concurrent.futures import ThreadPoolExecutor, wait
import os
import re
import time
from urllib.parse import unquote

import httpx

from app.config import load_local_settings
from app.services.duplicates import Drug, Ingredient

DETAIL_ENDPOINT = (
    "https://apis.data.go.kr/1471000/DrugPrdtPrmsnInfoService08/"
    "getDrugPrdtPrmsnDtlInq08"
)
INGREDIENT_ENDPOINT = (
    "https://apis.data.go.kr/1471000/DrugPrdtPrmsnInfoService08/"
    "getDrugPrdtMcpnDtlInq08"
)
TIMEOUT = 60.0
ROWS = 100
SUCCESS_CODES = {"00", "0", "0000"}
NO_DATA_CODES = {"03"}


# 키 없는 검색 표본과 같은 품목코드를 사용한다. 실제 서비스
# 조회를 대신하는 자료가 아니라 검색→선택→비교 흐름을 확인하는 fixture다.
SAMPLE_DRUGS = {
    "202106092": Drug(
        "202106092",
        "타이레놀정500밀리그람(아세트아미노펜)",
        (Ingredient("M040353", "아세트아미노펜"),),
    ),
    "196800036": Drug(
        "196800036",
        "판콜에이내복액",
        (
            Ingredient("M040353", "아세트아미노펜"),
            Ingredient("M050058", "구아이페네신"),
            Ingredient("M222724", "페닐레프린염산염"),
            Ingredient("M223183", "카페인무수물"),
            Ingredient("M223211", "클로르페니라민말레산염"),
            Ingredient("M223287", "펜톡시베린시트르산염"),
        ),
    ),
    "197900171": Drug(
        "197900171",
        "후시딘연고(퓨시드산나트륨)",
        (Ingredient("M243954", "퓨시드산나트륨"),),
    ),
    "202005623": Drug(
        "202005623",
        "어린이타이레놀산160밀리그램(아세트아미노펜)",
        (Ingredient("M279100", "아세트아미노펜과립"),),
    ),
}


class IngredientSourceError(ValueError):
    """외부 자료를 비교 가능한 형태로 읽지 못했다."""


def _normalized(value):
    return re.sub(r"\s+", "", str(value or "")).casefold()


def _request_items(endpoint, filter_name, item_seq, deadline=None):
    key = os.environ.get("MFDS_API_KEY", "")
    timeout = TIMEOUT if deadline is None else min(TIMEOUT, deadline - time.monotonic())
    if timeout <= 0:
        raise IngredientSourceError("성분 조회 시간 제한을 초과했습니다.")
    response = httpx.get(
        endpoint,
        params={
            "serviceKey": unquote(key),
            "pageNo": 1,
            "numOfRows": ROWS,
            "type": "json",
            filter_name: item_seq,
        },
        timeout=timeout,
    )
    response.raise_for_status()
    try:
        payload = response.json()
    except ValueError as error:
        raise IngredientSourceError("API가 JSON 응답을 반환하지 않았습니다.") from error

    data = payload.get("response", payload) if isinstance(payload, dict) else None
    header = data.get("header") if isinstance(data, dict) else None
    result_code = str(header.get("resultCode")) if isinstance(header, dict) else ""
    if result_code in NO_DATA_CODES:
        return []
    if result_code not in SUCCESS_CODES:
        raise IngredientSourceError("API가 오류 결과코드를 반환했습니다.")

    body = data.get("body")
    if not isinstance(body, dict):
        raise IngredientSourceError("API 응답 body 형식이 예상과 다릅니다.")
    try:
        total = int(body["totalCount"])
    except (KeyError, TypeError, ValueError) as error:
        raise IngredientSourceError("API 응답 totalCount가 올바르지 않습니다.") from error

    items = body.get("items", [])
    if isinstance(items, dict):
        items = items.get("item", [])
        if isinstance(items, dict):
            items = [items]
    if items is None:
        items = []
    if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
        raise IngredientSourceError("API 응답 items 형식이 예상과 다릅니다.")
    if total > ROWS or len(items) != total:
        raise IngredientSourceError("선택 품목의 API 응답이 한 페이지에서 완결되지 않았습니다.")
    if any(str(item.get("ITEM_SEQ", "")) != item_seq for item in items):
        raise IngredientSourceError("API 응답 품목코드가 요청과 다릅니다.")
    return items


def _map_ingredients(detail, rows):
    expected = {
        _normalized(name)
        for name in re.findall(r"성분명\s*:\s*([^|;]+)", detail.get("MATERIAL_NAME") or "")
        if _normalized(name)
    }
    mapped = {}
    observed = set()
    complete = bool(expected and rows)
    for row in rows:
        code = str(row.get("MTRAL_CODE") or "").strip()
        name = str(row.get("MTRAL_NM") or "").strip()
        normalized = _normalized(name)
        if not code or not name or normalized not in expected:
            complete = False
            continue
        if code in mapped and mapped[code] != name:
            raise IngredientSourceError("같은 원료코드에 서로 다른 성분명이 있습니다.")
        mapped[code] = name
        observed.add(normalized)
    complete = complete and observed == expected and bool(mapped)
    ingredients = tuple(Ingredient(code, name) for code, name in sorted(mapped.items()))
    return ingredients, complete


def _fetch_drug(item_seq, deadline=None):
    def request(endpoint, name):
        return (_request_items(endpoint, name, item_seq) if deadline is None
                else _request_items(endpoint, name, item_seq, deadline=deadline))

    details = request(DETAIL_ENDPOINT, "item_seq")
    if len(details) != 1 or not str(details[0].get("ITEM_NAME") or "").strip():
        return Drug(item_seq, item_seq, (), False), {
            "item_seq": item_seq,
            "kind": "not_found",
            "message": "허가 상세에서 품목을 확인하지 못했습니다.",
        }

    detail = details[0]
    rows = request(INGREDIENT_ENDPOINT, "Item_seq")
    ingredients, complete = _map_ingredients(detail, rows)
    drug = Drug(item_seq, str(detail["ITEM_NAME"]).strip(), ingredients, complete)
    if complete:
        return drug, None
    return drug, {
        "item_seq": item_seq,
        "kind": "incomplete",
        "message": "주성분 응답을 허가 상세의 전체 유효성분과 대조하지 못했습니다.",
    }


def fetch_selected_drugs(item_seqs, timeout_seconds=None):
    """선택 품목만 조회해 비교 자료와 품목별 확인 상태를 반환한다."""
    load_local_settings()
    selected = list(dict.fromkeys(item_seqs))
    key = os.environ.get("MFDS_API_KEY", "")
    if not key:
        requested = selected or list(SAMPLE_DRUGS)
        drugs = {}
        issues = []
        for item_seq in requested:
            drug = SAMPLE_DRUGS.get(item_seq)
            if drug is None:
                drug = Drug(item_seq, item_seq, (), False)
                issues.append({
                    "item_seq": item_seq,
                    "kind": "sample_missing",
                    "message": "키 없는 표본에 없는 품목이라 성분을 확인하지 못했습니다.",
                })
            drugs[item_seq] = drug
        return drugs, {
            "sample": True,
            "source": "검색 기능과 맞춘 고정 시연 표본",
            "as_of": "실제 조회 결과 아님",
            "issues": issues,
        }

    drugs = {}
    issues = []

    def fetch(item_seq, deadline=None):
        try:
            drug, issue = _fetch_drug(item_seq) if deadline is None else _fetch_drug(item_seq, deadline)
        except (httpx.HTTPError, IngredientSourceError, KeyError, TypeError):
            drug = Drug(item_seq, item_seq, (), False)
            issue = {
                "item_seq": item_seq,
                "kind": "source_error",
                "message": "공식 API 조회 또는 응답 검증에 실패했습니다.",
            }
        return drug, issue

    if timeout_seconds is None or not selected:
        results = {item_seq: fetch(item_seq) for item_seq in selected}
    else:
        deadline = time.monotonic() + timeout_seconds
        pool = ThreadPoolExecutor(max_workers=min(len(selected), 5))
        futures = {pool.submit(fetch, item_seq, deadline): item_seq for item_seq in selected}
        try:
            done, pending = wait(futures, timeout=max(0, deadline - time.monotonic()))
            results = {futures[future]: future.result() for future in done}
            for future in pending:
                item_seq = futures[future]
                future.cancel()
                results[item_seq] = (Drug(item_seq, item_seq, (), False), {
                    "item_seq": item_seq, "kind": "timeout", "message": "성분 조회 시간 제한을 초과했습니다.",
                })
        finally:
            pool.shutdown(wait=False, cancel_futures=True)

    for item_seq in selected:
        drug, issue = results[item_seq]
        drugs[item_seq] = drug
        if issue:
            issues.append(issue)
    return drugs, {
        "sample": False,
        "source": "식품의약품안전처 의약품 제품 허가정보08 실시간 조회",
        "as_of": date.today().isoformat(),
        "issues": issues,
    }
