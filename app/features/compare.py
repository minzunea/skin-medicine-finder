from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from app.views import templates
from app.services.selection import selected_items, selection_url
from app.features.search import named_items
from app.schemas import MIN_COMPARE_ITEMS, MAX_SELECTED_ITEMS
from app.features.contraindications import _check_item_seqs, _error_result
from app.services.duplicates import compare_ingredients
from app.services.dur_api_check import DURMappingUnavailable, evaluate_api_mapping, load_dur_mapping
from app.services.ingredient_data import fetch_selected_drugs

router = APIRouter()
COMPARE_TIMEOUT = 20.0


@router.post("/compare/check")
async def check(request: Request):
    form = await request.form()
    try:
        selected = _check_item_seqs(form.getlist("item_seq"))
    except ValueError as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)

    try:
        drugs, metadata = await run_in_threadpool(fetch_selected_drugs, selected, COMPARE_TIMEOUT)
        duplicates = compare_ingredients(selected, drugs)
    except (OSError, ValueError):
        return JSONResponse({"error": "성분 자료를 불러오지 못했습니다."}, status_code=503)

    try:
        mapping = await run_in_threadpool(load_dur_mapping)
        dur = evaluate_api_mapping(selected, drugs, metadata, mapping)
    except (DURMappingUnavailable, OSError, ValueError) as exc:
        dur = _error_result(selected, str(exc))

    return JSONResponse({
        "duplicates": templates.get_template("compare/duplicate_result.html").render(
            request=request, result=duplicates, metadata=metadata, error=None),
        "dur": templates.get_template("compare/dur_result.html").render(request=request, result=dur),
    })


@router.get("/compare", response_class=HTMLResponse)
def page(request: Request):
    selected = selected_items(request)
    return templates.TemplateResponse(
        request=request,
        name="compare.html",
        context={"selected": selected, "selected_drugs": named_items(selected[:MAX_SELECTED_ITEMS]), "min_items": MIN_COMPARE_ITEMS, "max_items": MAX_SELECTED_ITEMS, "duplicates_url": selection_url("/compare/duplicates", selected),
                    "dur_url": selection_url("/compare/contraindications", selected),
                    "search_url": selection_url("/", selected), "photo_url": selection_url("/photo", selected),
                    "active": "compare", "title": "약 비교", "description": "선택한 약의 병용금기와 동일성분 중복을 확인하는 공간입니다."},
    )
