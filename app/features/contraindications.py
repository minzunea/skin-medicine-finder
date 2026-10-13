import os

import httpx
from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from app.views import templates


router = APIRouter(prefix="/compare/contraindications")

# 실제 API 연결 시 주소와 인증 방식을 수정
PLACEHOLDER_API_URL = "https://api.dur.example/contraindications"
API_URL = os.getenv("DUR_API_URL", PLACEHOLDER_API_URL)
API_KEY = os.getenv("DUR_API_KEY")


def parse_api_result(data):
    """
    현재 구현에서 사용하는 임시 API 응답 형식:

    병용금기 있음:
    {
        "is_contraindicated": true,
        "reasons": ["병용금기 사유"]
    }

    병용금기 없음:
    {
        "is_contraindicated": false,
        "reasons": []
    }

    판정 불가:
    {
        "is_contraindicated": null,
        "reasons": []
    }

    실제 API 연결 시 이 함수를 해당 응답 명세에 맞춰 수정.
    """
    if not isinstance(data, dict):
        return "API 응답 형식이 올바르지 않아 판정하지 못했습니다."

    # True, False만 판정값으로 인정.
    # 누락, null, 문자열 등은 '병용금기 없음'으로 처리하지 않음.
    is_contraindicated = data.get("is_contraindicated")

    if not isinstance(is_contraindicated, bool):
        return (
            "병용금기 여부를 판정하지 못했습니다. "
            "약물 조회 결과와 API 응답 형식을 확인해 주세요."
        )

    if is_contraindicated is False:
        return (
            "조회한 데이터에서 두 약물의 병용금기 정보가 "
            "확인되지 않았습니다. "
            "이 결과만으로 함께 복용해도 안전하다고 판단할 수는 없습니다."
        )

    # 병용금기 사유는 문자열 또는 문자열 목록으로 처리.
    reasons = data.get("reasons")

    if isinstance(reasons, str):
        reason_text = reasons.strip()

    elif isinstance(reasons, list):
        reason_text = " / ".join(
            reason.strip()
            for reason in reasons
            if isinstance(reason, str) and reason.strip()
        )

    else:
        reason_text = ""

    if reason_text:
        return (
            "두 약물은 병용금기입니다. "
            f"사유: {reason_text} "
            "함께 복용하기 전에 의사 또는 약사에게 확인해 주세요."
        )

    return (
        "두 약물은 병용금기입니다. "
        "API에서 상세 사유를 제공하지 않았습니다. "
        "함께 복용하기 전에 의사 또는 약사에게 확인해 주세요."
    )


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

    elif not API_URL or API_URL == PLACEHOLDER_API_URL:
        result = (
            "API 연결 준비 중입니다. "
            "아직 병용금기 검사를 수행하지 않았습니다."
        )

    elif not API_KEY:
        result = (
            "API 인증 키가 설정되지 않아 "
            "검사를 수행하지 못했습니다."
        )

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

            # 병용금기 있음 / 없음 / 판정 불가 구분
            result = parse_api_result(data)

        except httpx.TimeoutException:
            result = (
                "API 응답 시간이 초과되어 검사를 완료하지 못했습니다. "
                "잠시 후 다시 시도해 주세요."
            )

        except httpx.HTTPStatusError as error:
            result = (
                "API 오류로 검사를 완료하지 못했습니다. "
                f"(상태 코드: {error.response.status_code})"
            )

        except httpx.RequestError:
            result = "API 연결에 실패하여 검사를 완료하지 못했습니다."

        except ValueError:
            result = "API 응답을 해석할 수 없어 판정하지 못했습니다."

    # JavaScript가 결과 영역만 가져와 현재 화면에 표시
    return templates.TemplateResponse(
        request=request,
        name="compare/contraindications.html",
        context={
            "items": items,
            "result": result
        }
    )
