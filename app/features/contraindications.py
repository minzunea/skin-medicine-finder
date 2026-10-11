import os

import httpx
from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.views import templates


router = APIRouter(prefix="/compare/contraindications")

# 실제 API 연결 시 주소와 인증 방식을 수정
API_URL = "https://api.dur.example/contraindications"
API_KEY = os.getenv("DUR_API_KEY")


# 주소로 직접 접속하면 전체 비교 화면으로 이동
@router.get("")
async def show_form():
    return RedirectResponse(url="/compare", status_code=303)


# 입력받은 약물을 확인하고 결과 HTML 반환
@router.post("", response_class=HTMLResponse)
async def check_contraindications(
    request: Request,
    drug1: str = Form(...),
    drug2: str = Form(...)
):
    items = [drug1.strip(), drug2.strip()]

    if not all(items):
        result = "약물 이름을 두 개 모두 입력해 주세요."

    elif API_URL == "https://api.dur.example/contraindications":
        result = "API 연결 준비 중입니다. 아직 병용금기 검사를 수행하지 않았습니다."

    elif not API_KEY:
        result = "API 인증 키가 설정되지 않아 검사를 수행하지 못했습니다."

    else:
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                response = await client.post(
                    API_URL,
                    headers={
                        "Authorization": f"Bearer {API_KEY}"
                    },
                    json={
                        "items": items
                    }
                )

                response.raise_for_status()
                data = response.json()

            if isinstance(data, dict):
                result = data.get("contraindications") or (
                    "검사 결과를 확인할 수 없습니다."
                )
            else:
                result = "API 응답 형식을 확인할 수 없습니다."

        except httpx.TimeoutException:
            result = "API 응답 시간이 초과되었습니다. 잠시 후 다시 시도해 주세요."

        except httpx.HTTPStatusError as error:
            result = (
                f"API 오류가 발생했습니다. "
                f"(상태 코드: {error.response.status_code})"
            )

        except httpx.RequestError:
            result = "API 연결에 실패했습니다."

        except ValueError:
            result = "API 응답을 해석할 수 없습니다."

    # JavaScript가 이 HTML에서 결과 영역만 가져와 현재 화면에 표시
    return templates.TemplateResponse(
        request=request,
        name="compare/contraindications.html",
        context={
            "items": items,
            "result": result
        }
    )
