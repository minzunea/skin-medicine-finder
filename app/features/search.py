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

# .env의 MFDS_API_KEY 로드 (쉘 환경변수 우선)
load_local_settings()

# e약은요 API 주소, 타임아웃(초), 최대 조회 건수
API_URL = "https://apis.data.go.kr/1471000/DrbEasyDrugInfoService/getDrbEasyDrugList"
TIMEOUT = 10.0
MAX_RESULTS = 30

# 검색 기준 → e약은요 질의 파라미터
SEARCH_FIELDS = {"name": "itemName", "symptom": "efcyQesitm"}

# 공공데이터포털 공통 결과코드. 00은 정상, 03은 "조건에 맞는 데이터 없음"으로
# 둘 다 API 실패가 아님. 그 외 코드는 실패로 취급
RESULT_CODE_OK = "00"
RESULT_CODE_NO_DATA = "03"

# 상세 화면 표시 필드와 라벨
DETAIL_FIELDS = [
    ("efcyQesitm", "효능"),
    ("useMethodQesitm", "용법"),
    ("atpnWarnQesitm", "사용 전 경고"),
    ("atpnQesitm", "사용상 주의사항"),
    ("intrcQesitm", "상호작용"),
    ("seQesitm", "부작용"),
    ("depositMethodQesitm", "보관법"),
]

# 페이지 공통 템플릿 값
PAGE_CONTEXT = {
    "active": "search",
    "title": "약 검색",
    "description": "약 이름이나 증상 키워드로 약을 찾아보세요.",
}

# 품목명 캐시(item_seq → 이름). 조회로 확인된 품목만 저장함.
# ponytail: 프로세스 메모리 캐시, 워커별로 따로 채워짐. 공유 필요 시 공통 저장소로.
_names = {}


def api_key():
    # 키가 없으면 표본 모드로 동작함
    return os.getenv("MFDS_API_KEY")


def request_items(*params, page=1):
    """e약은요 목록을 조회해 (품목 목록, 총건수)를 반환함."""
    # 복호 후 재인코딩: Decoding/Encoding 키 모두 동작
    service_key = quote(unquote(api_key() or ""), safe="")
    query = "&".join(
        (f"serviceKey={service_key}", "type=json", f"numOfRows={MAX_RESULTS}", f"pageNo={page}") + params
    )
    response = httpx.get(f"{API_URL}?{query}", timeout=TIMEOUT)
    response.raise_for_status()
    # 인증 실패·한도 초과는 XML로 와서 .json()이 ValueError를 냄
    data = response.json()
    header = data.get("header") if isinstance(data, dict) else None
    result_code = header.get("resultCode") if isinstance(header, dict) else None

    # NODATA_ERROR(03)는 "조건에 맞는 데이터 없음"이라는 정상 응답, 실패 아님
    if result_code == RESULT_CODE_NO_DATA:
        return [], 0
    # 그 외 resultCode가 00이 아니면 HTTP 200으로 온 오류 응답임
    # (과거엔 이 경우를 items 없음과 구분 못해 "검색 결과 0건"으로 보였음)
    if result_code != RESULT_CODE_OK:
        raise ValueError(f"e약은요 API가 오류를 반환했습니다 (resultCode={result_code})")

    # resultCode가 00이면 body가 반드시 있어야 함. 없으면 구조 이상
    body = data.get("body")
    if not isinstance(body, dict):
        raise ValueError("e약은요 API 응답 구조가 예상과 다릅니다 (body)")

    items = body.get("items")
    if items is None:
        items = []
    # 목록이 아니거나 화면·선택 연결에 필요한 식별자/이름이 빠진 항목이
    # 섞이면 여기서 실패시킨다. 렌더링 중 KeyError로 500이 나면 안 된다.
    if not isinstance(items, list) or not all(
        isinstance(item, dict)
        and isinstance(item.get("itemSeq"), str)
        and item["itemSeq"].strip()
        and isinstance(item.get("itemName"), str)
        and item["itemName"].strip()
        for item in items
    ):
        raise ValueError("e약은요 API 응답 구조가 예상과 다릅니다 (items)")

    # 이름 캐시 갱신
    for item in items:
        _names[item["itemSeq"]] = item.get("itemName", "")
    return items, (body.get("totalCount") or 0)


def sample_search(field, term):
    """키 없을 때의 표본 검색 (API와 같은 구조 반환)."""
    # 해당 필드에 검색어가 포함된 표본만
    matches = [drug for drug in SAMPLE_DRUGS if term in drug.get(field, "")]
    # 선택 목록 이름 표시용 캐시
    for drug in SAMPLE_DRUGS:
        _names[drug["itemSeq"]] = drug["itemName"]
    return matches, len(matches)


def find_one(item_seq):
    """품목기준코드로 한 건을 조회함. 없으면 None."""
    # 표본 모드면 표본에서 찾음
    if not api_key():
        return next((drug for drug in SAMPLE_DRUGS if drug["itemSeq"] == item_seq), None)
    items, _ = request_items(f"itemSeq={quote(item_seq)}")
    return items[0] if items else None


def page_url(path, selected, **extra):
    """선택 목록과 검색 상태를 함께 유지하는 링크를 만듦."""
    url = selection_url(path, selected)
    # 값이 있는 추가 파라미터만 붙임
    query = urlencode({name: value for name, value in extra.items() if value})
    if not query:
        return url
    return f"{url}{'&' if '?' in url else '?'}{query}"


def named_items(selected, **extra):
    """선택 목록을 (이름, 해제 링크) 표시용으로 변환함."""
    items = []
    for item_seq in selected:
        name = _names.get(item_seq)
        if name is None:
            try:
                drug = find_one(item_seq)
            except (httpx.HTTPError, ValueError, KeyError):
                drug = None
            # 못 찾은 코드는 코드 그대로 표시하고 캐시하지 않음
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
    # 페이지 공통 값(PAGE_CONTEXT) 위에 화면별 값을 덮어씀
    return templates.TemplateResponse(
        request=request, name=name, context={**PAGE_CONTEXT, **context},
    )


@router.get("/", response_class=HTMLResponse)
def page(request: Request):
    """검색 화면: 검색어 검증 → 조회(API/표본) → 렌더링."""
    # 선택 목록은 URL의 item_seq에서 복원 (상한까지)
    selected = selected_items(request)[:MAX_SELECTED_ITEMS]
    # 검색어·기준 파싱 (모르는 기준은 이름으로)
    query = request.query_params.get("q", "").strip()
    try:
        page_number = max(1, min(int(request.query_params.get("page", "1")), 10000))
    except ValueError:
        page_number = 1
    by = request.query_params.get("by", "name")
    if by not in SEARCH_FIELDS:
        by = "name"

    # 템플릿에 넘길 값
    view = {
        "query": query,
        "by": by,
        "sample_mode": not api_key(),
        "sample_drug_names": [drug["itemName"] for drug in SAMPLE_DRUGS] if not api_key() and not query else [],
        "max_selected_items": MAX_SELECTED_ITEMS,
        "selected": selected,
        "photo_url": page_url("/photo", selected),
        "selected_drugs": named_items(selected, q=query, by=by),
        "search_url": page_url("/", selected, q=query, by=by),
        "compare_url": page_url("/compare", selected),
        "matches": [],
        "total": 0,
        "error": None,
        "page_number": page_number,
        "prev_url": None,
        "next_url": None,
    }

    # q만 있고 비었으면 오류, 아예 없으면 첫 화면
    if "q" in request.query_params and not query:
        return render(request, "search.html", **{**view, "error": "검색어를 입력해 주세요."})
    if not query:
        return render(request, "search.html", **view)

    # 실패는 빈 결과가 아니라 오류 안내로 표시
    try:
        field = SEARCH_FIELDS[by]
        if api_key():
            items, total = request_items(f"{field}={quote(query)}", page=page_number) if page_number > 1 else request_items(f"{field}={quote(query)}")
        else:
            items, total = sample_search(field, query)
            items = items[(page_number - 1) * MAX_RESULTS:page_number * MAX_RESULTS]
    except httpx.TimeoutException:
        view["error"] = "의약품 정보 조회가 지연되고 있습니다. 잠시 후 다시 시도해 주세요."
    except (httpx.HTTPError, ValueError, KeyError):
        view["error"] = "의약품 정보를 불러오지 못했습니다. 인증키 설정과 네트워크를 확인해 주세요."
    else:
        # 결과마다 상세·선택 링크 생성
        view["total"] = total
        if page_number > 1:
            view["prev_url"] = page_url("/", selected, q=query, by=by, page=page_number - 1)
        if page_number * MAX_RESULTS < int(total):
            view["next_url"] = page_url("/", selected, q=query, by=by, page=page_number + 1)
        view["matches"] = [
            {
                "item_seq": item["itemSeq"],
                "name": item["itemName"],
                "company": item.get("entpName", ""),
                "selected": item["itemSeq"] in selected,
                "detail_url": page_url(f"/drug/{item['itemSeq']}", selected, q=query, by=by, page=page_number),
                "select_url": page_url("/", selected + [item["itemSeq"]], q=query, by=by, page=page_number),
                "remove_url": page_url("/", [s for s in selected if s != item["itemSeq"]], q=query, by=by, page=page_number),
            }
            for item in items
        ]
    return render(request, "search.html", **view)


@router.get("/drug/{item_seq}", response_class=HTMLResponse)
def detail(request: Request, item_seq: str):
    """상세 화면: 품목 1건을 조회해 DETAIL_FIELDS 섹션으로 보여줌."""
    # 선택 목록은 URL의 item_seq에서 복원 (상한까지)
    selected = selected_items(request)[:MAX_SELECTED_ITEMS]
    query = request.query_params.get("q", "").strip()
    by = request.query_params.get("by", "name")
    page_number = request.query_params.get("page", "1")

    # 기본값. 조회 성공 시 drug를 채움
    view = {
        "title": "약 상세정보",
        "description": "선택한 약의 효능과 주의사항을 확인하세요.",
        "sample_mode": not api_key(),
        "max_selected_items": MAX_SELECTED_ITEMS,
        "selected": selected,
        "photo_url": page_url("/photo", selected),
        "back_url": page_url("/", selected, q=query, by=by, page=page_number),
        "search_url": page_url("/", selected, q=query, by=by),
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
        # 없는 코드면 안내 문구만 표시
        if drug is None:
            view["error"] = "해당 품목기준코드의 약을 찾지 못했습니다."
        else:
            view["title"] = drug["itemName"]
            view["drug"] = {
                "item_seq": drug["itemSeq"],
                "name": drug["itemName"],
                "company": drug.get("entpName", ""),
                # 값이 있는 항목만 (라벨, 본문)으로 만듦
                "sections": [(label, drug[field]) for field, label in DETAIL_FIELDS if drug.get(field)],
                "selected": item_seq in selected,
                "select_url": page_url("/", selected + [item_seq], q=query, by=by),
                "remove_url": page_url("/", [s for s in selected if s != item_seq], q=query, by=by),
            }
    view["selected_drugs"] = named_items(selected, q=query, by=by, page=page_number)
    return render(request, "drug_detail.html", **view)
