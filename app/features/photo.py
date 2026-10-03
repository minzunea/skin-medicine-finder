from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.views import templates

router = APIRouter()


@router.get("/photo", response_class=HTMLResponse)
def page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="photo.html",
        context={"active": "photo", "title": "사진 분류", "description": "피부 사진의 분류 후보를 확인하는 공간입니다."},
    )
