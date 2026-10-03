from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.views import templates

router = APIRouter()


@router.get("/compare", response_class=HTMLResponse)
def page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="compare.html",
        context={"active": "compare", "title": "약 비교", "description": "선택한 약의 병용금기와 동일성분 중복을 확인하는 공간입니다."},
    )
