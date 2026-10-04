from fastapi import APIRouter, Request, Form
from fastapi.responses import HTMLResponse
from app.views import templates

# 병용금기 라우터
router = APIRouter(prefix="/compare/contraindications")

@router.get("", response_class=HTMLResponse)
async def show_form(request: Request):
    return templates.TemplateResponse("compare/contraindications.html", {
        "request": request,
        "result": None
    })

@router.post("", response_class=HTMLResponse)
async def check_contraindications(
    request: Request,
    drug1: str = Form(...),
    drug2: str = Form(...)
):
    if drug1.lower() == "aspirin" and drug2.lower() == "warfarin":
        result = "병용금기 있음: 출혈 위험 증가"
    else:
        result = "병용금기 없음"

    return templates.TemplateResponse("compare/contraindications.html", {
        "request": request,
        "drug1": drug1,
        "drug2": drug2,
        "result": result
    })
