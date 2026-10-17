from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.views import templates
from app.services.selection import selected_items, selection_url

router = APIRouter()


@router.get("/compare", response_class=HTMLResponse)
def page(request: Request):
    selected = selected_items(request)
    return templates.TemplateResponse(
        request=request,
        name="compare.html",
        context={"selected": selected, "duplicates_url": selection_url("/compare/duplicates", selected),
                    "dur_url": selection_url("/compare/contraindications", selected),
                    "search_url": selection_url("/", selected), 
                    "active": "compare", "title": "약 비교", "description": "선택한 약의 병용금기와 동일성분 중복을 확인하는 공간입니다."},
    )
