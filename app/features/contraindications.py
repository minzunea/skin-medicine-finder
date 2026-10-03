from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.views import templates

router = APIRouter(prefix="/compare/contraindications")


@router.get("", response_class=HTMLResponse)
def block(request: Request):
    """이 기능의 블록만 렌더링하는 개발용 경로."""
    return templates.TemplateResponse(
        request=request, name="compare/contraindications.html", context={}
    )
