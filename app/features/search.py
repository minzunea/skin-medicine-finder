from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.views import templates

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="search.html",
        context={"active": "search", "title": "약 검색", "description": "약 이름이나 증상 키워드로 약을 찾아보세요."},
    )
