import sqlite3
from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from app.views import templates
from app.schemas import MIN_COMPARE_ITEMS, MAX_SELECTED_ITEMS
from app.services.duplicates import compare_ingredients
from app.services.ingredient_data import load_drugs
from app.services.selection import selected_items, selection_url

router = APIRouter(prefix="/compare/duplicates")


@router.get("", response_class=HTMLResponse)
def page(request: Request):
    selected = selected_items(request)
    context = {"active": "compare", "title": "동일성분 중복 확인",
               "description": "선택한 약의 유효성분을 원료코드로 비교합니다.",
               "search_url": selection_url("/", selected), "compare_url": selection_url("/compare", selected), "min_compare_items": MIN_COMPARE_ITEMS, "max_selected_items": MAX_SELECTED_ITEMS, "selected": selected, "result": None, "error": None,
               "drugs": {}, "metadata": None}
    status = 200
    try:
        drugs, metadata = load_drugs()
        context.update(drugs=drugs, metadata=metadata)
        if "check" in request.query_params:
            context["result"] = compare_ingredients(selected, drugs)
    except ValueError as error:
        context["error"] = str(error)
        status = 400
    except (sqlite3.Error, OSError):
        context["error"] = "성분 자료를 불러오지 못했습니다. DB 설정과 자료를 확인해 주세요."
        status = 503
    return templates.TemplateResponse(request=request, name="duplicates.html", context=context, status_code=status)
