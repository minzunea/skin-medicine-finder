from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from app.schemas import MAX_SELECTED_ITEMS
from app.views import templates

router = APIRouter()


@router.get("/cabinet", response_class=HTMLResponse)
def page(request: Request):
    # 등록된 약 목록은 서버에 없다. 정적 셸만 내려주고 실데이터는 cabinet.js가
    # localStorage에서 읽어 그린다.
    return templates.TemplateResponse(
        request=request,
        name="cabinet.html",
        context={
            "active": "cabinet", "title": "내 상비약함", "description": "등록한 약의 유효기간을 확인하세요.",
            "max_selected_items": MAX_SELECTED_ITEMS,
        },
    )
