from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse
from app.views import templates
import httpx
import os

router = APIRouter(prefix="/compare/contraindications")

# DUR API 엔드포인트와 인증 키 (환경변수에서 불러오기)
API_URL = "https://api.dur.example/contraindications"
API_KEY = os.getenv("DUR_API_KEY")

@router.get("", response_class=HTMLResponse)
async def show_form(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="compare/contraindications_page.html",
        context={
            "active": "compare",
            "title": "병용금기 확인",
            "description": "두 약물을 입력하고 병용금기 정보를 확인하세요.",
            "items": [],
            "result": None
        }
    )

@router.post("", response_class=HTMLResponse)
async def check_contraindications(
    request: Request,
    drug1: str = Form(...),
    drug2: str = Form(...)
):
    items = [drug1, drug2]
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                API_URL,
                headers={"Authorization": f"Bearer {API_KEY}"},
                json={"items": items}
            )
        if response.status_code == 200:
            data = response.json()
            result = data.get("contraindications", [])
            if not result:
                result = "검사 미완료 (일부 품목 미확인)"
        else:
            result = "API 오류 발생"
    except Exception:
        result = "API 연결 실패"

        return templates.TemplateResponse(
        request=request,
        name="compare/contraindications_page.html",
        context={
            "active": "compare",
            "title": "병용금기 확인",
            "description": "두 약물을 입력하고 병용금기 정보를 확인하세요.",
            "items": items,
            "result": result
        }
    )
