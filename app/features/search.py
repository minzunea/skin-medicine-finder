import os
from urllib.parse import quote, unquote, urlencode

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.config import load_local_settings
from app.features.search_sample import SAMPLE_DRUGS
from app.schemas import MAX_SELECTED_ITEMS
from app.services.selection import selected_items, selection_url
from app.views import templates

router = APIRouter()

# 로컬 .env의 MFDS_API_KEY를 읽습니다. 쉘 환경변수가 이미 있으면 그 값이 우선합니다.
load_local_settings()

API_URL = "https://apis.data.go.kr/1471000/DrbEasyDrugInfoService/getDrbEasyDrugList"
TIMEOUT = 10.0
MAX_RESULTS = 30

# 폼의 검색 기준 값 → e약은요 질의 파라미터. 이름과 효능(증상) 모두 서버에서 검색합니다.
SEARCH_FIELDS = {"name": "itemName", "symptom": "efcyQesitm"}

# 공공데이터포털 공통 결과코드. 00은 정상, 03은 "조건에 맞는 데이터 없음"으로
# 둘 다 API 실패가 아닙니다. 그 외 코드는 실패로 취급합니다.
RESULT_CODE_OK = "00"
RESULT_CODE_NO_DATA = "03"

# 상세 화면에 보여줄 응답 필드와 표시 이름입니다.
DETAIL_FIELDS = [
    ("efcyQesitm", "효능"),
    ("useMethodQesitm", "용법"),
    ("atpnWarnQesitm", "사용 전 경고"),
    ("atpnQesitm", "사용상 주의사항"),
    ("intrcQesitm", "상호작용"),
    ("seQesitm", "부작용"),
    ("depositMethodQesitm", "보관법"),
]

PAGE_CONTEXT = {
    "active": "search",
    "title": "약 검색",
    "description": "약 이름이나 증상 키워드로 약을 찾아보세요.",
}

# 검색 결과에서 본 품목명을 재사용해 선택 목록 표시에 추가 호출을 줄입니다.
# 조회로 확인한 품목만 넣습니다. 그래야 키 개수가 실제 품목 수 안에서 멈추고,
# URL로 들어온 임의의 item_seq가 메모리에 쌓이지 않습니다.
# ponytail: 프로세스 메모리 캐시. 워커가 여러 개면 워커마다 따로 채워집니다. 공유가 필요해지면 공통 저장소로 옮깁니다.
_names = {}


def api_key():
    return os.getenv("MFDS_API_KEY")


def request_items(*params):
    """e약은요 목록을 조회해 (품목 목록, 총건수)를 반환합니다."""
    # 인증키는 한 번 복호한 뒤 다시 인코딩합니다. 그래야 README가 안내하는 Decoding 키와
    # 이미 인코딩된 Encoding 키가 모두 동작하고, 수집 스크립트와 같은 .env 값을 공유할 수 있습니다.
    service_key = quote(unquote(api_key() or ""), safe="")
    query = "&".join(
        (f"serviceKey={service_key}", "type=json", f"numOfRows={MAX_RESULTS}", "pageNo=1") + params
    )
    response = httpx.get(f"{API_URL}?{query}", timeout=TIMEOUT)
    response.raise_for_status()
    # 인증 실패·한도 초과는 JSON이 아닌 XML로 돌아오므로 .json()에서 ValueError가 납니다.
    data = response.json()
    header = data.get("header") if isinstance(data, dict) else None
    result_code = header.get("resultCode") if isinstance(header, dict) else None

    # NODATA_ERROR(03)는 "조건에 맞는 데이터 없음"이라는 정상 응답이지 실패가 아닙니다.
    if result_code == RESULT_CODE_NO_DATA:
        return [], 0
    # 그 외 resultCode가 00이 아니면 HTTP 200으로 온 오류 응답입니다.
    # 과거엔 이 경우를 items 없음과 구분하지 못해 "검색 결과 0건"으로 보였습니다.
    if result_code != RESULT_CODE_OK:
        raise ValueError(f"e약은요 API가 오류를 반환했습니다 (resultCode={result_code})")

    # resultCode가 00이면 body가 반드시 있어야 하는 구조입니다. 없으면 구조 이상입니다.
    body = data.get("body")
    if not isinstance(body, dict):
        raise ValueError("e약은요 API 응답 구조가 예상과 다릅니다 (body)")

    items = body.get("items")
    if items is None:
        items = []
    # 구조가 예상과 다르면(목록이 아니거나 itemSeq가 없는 항목) 여기서 바로 실패시킵니다.
    # 과거엔 이런 경우 아래 for문에서 바로 500이 났습니다.
    if not isinstance(items, list) or not all(
        isinstance(item, dict) and "itemSeq" in item for item in items
    ):
        raise ValueError("e약은요 API 응답 구조가 예상과 다릅니다 (items)")

    for item in items:
        _names[item["itemSeq"]] = item.get("itemName", "")
    return items, (body.get("totalCount") or 0)


def sample_search(field, term):
    """인증키가 없을 때 쓰는 표본 검색. 실제 API와 같은 자료 구조를 돌려줍니다."""
    matches = [drug for drug in SAMPLE_DRUGS if term in drug.get(field, "")]
    for drug in SAMPLE_DRUGS:
        _names[drug["itemSeq"]] = drug["itemName"]
    return matches, len(matches)


def find_one(item_seq):
    """품목기준코드로 한 건을 조회합니다. 없으면 None."""
    if not api_key():
        return next((drug for drug in SAMPLE_DRUGS if drug["itemSeq"] == item_seq), None)
    items, _ = request_items(f"itemSeq={quote(item_seq)}")
    return items[0] if items else None


def page_url(path, selected, **extra):
    """선택 목록과 검색 상태를 함께 유지하는 링크를 만듭니다."""
    url = selection_url(path, selected)
    query = urlencode({name: value for name, value in extra.items() if value})
    if not query:
        return url
    return f"{url}{'&' if '?' in url else '?'}{query}"


def named_items(selected, **extra):
    """선택 목록을 화면 표시용으로 바꿉니다. 이름을 모르면 조회하고, 선택 해제 링크를 함께 만듭니다."""
    items = []
    for item_seq in selected:
        name = _names.get(item_seq)
        if name is None:
            try:
                drug = find_one(item_seq)
            except (httpx.HTTPError, ValueError, KeyError):
                drug = None
            # 확인된 품목만 캐시합니다. 못 찾은 코드는 품목코드를 그대로 보여주고 캐시하지 않습니다.
            if drug:
                name = _names[item_seq] = drug["itemName"]
            else:
                name = item_seq
        items.append({
            "item_seq": item_seq,
            "name": name,
            "remove_url": page_url("/", [s for s in selected if s != item_seq], **extra),
        })
    return items


def render(request: Request, name, **context):
    return templates.TemplateResponse(
        request=request, name=name, context={**PAGE_CONTEXT, **context},
    )


@router.get("/", response_class=HTMLResponse)
def page(request: Request):
    selected = selected_items(request)[:MAX_SELECTED_ITEMS]
    query = request.query_params.get("q", "").strip()
    by = request.query_params.get("by", "name")
    if by not in SEARCH_FIELDS:
        by = "name"

    view = {
        "query": query,
        "by": by,
        "sample_mode": not api_key(),
        "max_selected_items": MAX_SELECTED_ITEMS,
        "selected": selected,
        "selected_drugs": named_items(selected, q=query, by=by),
        "nav_search_url": page_url("/", selected, q=query, by=by),
        "compare_url": page_url("/compare", selected),
        "matches": [],
        "total": 0,
        "error": None,
    }

    if "q" in request.query_params and not query:
        return render(request, "search.html", **{**view, "error": "검색어를 입력해 주세요."})
    if not query:
        return render(request, "search.html", **view)

    try:
        field = SEARCH_FIELDS[by]
        if api_key():
            items, total = request_items(f"{field}={quote(query)}")
        else:
            items, total = sample_search(field, query)
    except httpx.TimeoutException:
        view["error"] = "의약품 정보 조회가 지연되고 있습니다. 잠시 후 다시 시도해 주세요."
    except (httpx.HTTPError, ValueError, KeyError):
        view["error"] = "의약품 정보를 불러오지 못했습니다. 인증키 설정과 네트워크를 확인해 주세요."
    else:
        view["total"] = total
        view["matches"] = [
            {
                "item_seq": item["itemSeq"],
                "name": item["itemName"],
                "company": item.get("entpName", ""),
                "selected": item["itemSeq"] in selected,
                "detail_url": page_url(f"/drug/{item['itemSeq']}", selected, q=query, by=by),
                "select_url": page_url("/", selected + [item["itemSeq"]], q=query, by=by),
            }
            for item in items
        ]
    return render(request, "search.html", **view)


@router.get("/drug/{item_seq}", response_class=HTMLResponse)
def detail(request: Request, item_seq: str):
    selected = selected_items(request)[:MAX_SELECTED_ITEMS]
    query = request.query_params.get("q", "").strip()
    by = request.query_params.get("by", "name")

    view = {
        "title": "약 상세정보",
        "description": "선택한 약의 효능과 주의사항을 확인하세요.",
        "sample_mode": not api_key(),
        "max_selected_items": MAX_SELECTED_ITEMS,
        "selected": selected,
        "back_url": page_url("/", selected, q=query, by=by),
        "nav_search_url": page_url("/", selected, q=query, by=by),
        "compare_url": page_url("/compare", selected),
        "drug": None,
        "error": None,
    }

    try:
        drug = find_one(item_seq)
    except httpx.TimeoutException:
        view["error"] = "의약품 정보 조회가 지연되고 있습니다. 잠시 후 다시 시도해 주세요."
    except (httpx.HTTPError, ValueError, KeyError):
        view["error"] = "의약품 정보를 불러오지 못했습니다. 인증키 설정과 네트워크를 확인해 주세요."
    else:
        if drug is None:
            view["error"] = "해당 품목기준코드의 약을 찾지 못했습니다."
        else:
            view["title"] = drug["itemName"]
            view["drug"] = {
                "item_seq": drug["itemSeq"],
                "name": drug["itemName"],
                "company": drug.get("entpName", ""),
                "sections": [(label, drug[field]) for field, label in DETAIL_FIELDS if drug.get(field)],
                "selected": item_seq in selected,
                "select_url": page_url("/", selected + [item_seq], q=query, by=by),
                "remove_url": page_url("/", [s for s in selected if s != item_seq], q=query, by=by),
            }
    return render(request, "drug_detail.html", **view)
