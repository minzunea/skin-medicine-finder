import sqlite3
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from app.views import templates
from app.schemas import MAX_SELECTED_ITEMS
from app.services.ingredient_data import load_drugs
from app.services.selection import selected_items, selection_url

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def page(request: Request):
    selected = selected_items(request)
    query = request.query_params.get("q", "").strip()
    context = {"active": "search", "title": "약 검색", "description": "성분 자료에 있는 약을 이름으로 검색하고 비교할 약을 선택하세요.",
               "max_selected_items": MAX_SELECTED_ITEMS, "query": query, "selected": selected, "matches": [], "metadata": None, "error": None,
               "selected_drugs": [], "compare_url": selection_url("/compare", selected)}
    status = 200
    try:
        drugs, metadata = load_drugs()
        context["metadata"] = metadata
        context["selected_drugs"] = [{"item_seq": seq, "name": drugs[seq].name if seq in drugs else seq} for seq in selected]
        if len(selected) > MAX_SELECTED_ITEMS:
            context["error"] = f"비교할 약은 최대 {MAX_SELECTED_ITEMS}개까지 선택할 수 있습니다. 선택 목록에서 약을 제거해 주세요."
            status = 400
        if "q" in request.query_params and not query:
            context["error"] = "약 이름을 입력해 주세요."
            status = 400
        if query:
            tokens = query.casefold().split()
            matches = [drug for drug in drugs.values() if all(token in drug.name.casefold() for token in tokens)]
            context["total"] = len(matches)
            context["matches"] = matches[:50]
    except (sqlite3.Error, OSError):
        context["error"] = "성분 자료를 불러오지 못했습니다. DB 설정과 자료를 확인해 주세요."
        status = 503
    return templates.TemplateResponse(request=request, name="search.html", context=context, status_code=status)
