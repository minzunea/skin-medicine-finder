from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from app.views import templates
from app.schemas import MIN_COMPARE_ITEMS, MAX_SELECTED_ITEMS
from app.services.duplicates import compare_ingredients
from app.services.ingredient_data import fetch_selected_drugs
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
        # 비정상적으로 긴 목록도 외부 API 호출은 공통 선택 상한까지만 한다.
        drugs, metadata = fetch_selected_drugs(selected[:MAX_SELECTED_ITEMS])
        context.update(drugs=drugs, metadata=metadata)
        if "check" in request.query_params:
            context["result"] = compare_ingredients(selected, drugs)
    except ValueError as error:
        context["error"] = str(error)
        status = 400
    except OSError:
        context["error"] = "성분 자료 설정을 불러오지 못했습니다. 서버 설정을 확인해 주세요."
        status = 503
    name = "compare/duplicate_result.html" if request.query_params.get("fragment") == "1" else "duplicates.html"
    return templates.TemplateResponse(request=request, name=name, context=context, status_code=status)
