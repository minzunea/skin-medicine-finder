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
    return templates.TemplateResponse("compare/contraindications.html", {
        "request": request,
        "result": None,
        "items": []   # 빈 리스트라도 넘겨주기
    })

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

    return templates.TemplateResponse("compare/contraindications.html", {
        "request": request,
        "items": items,
        "result": result
    })

