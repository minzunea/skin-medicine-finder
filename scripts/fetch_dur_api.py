
"""식약처 DUR 성분정보 병용금기 API 전체 자료 수집."""

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

import httpx

from app.config import load_local_settings

URL = (
    "https://apis.data.go.kr/1471000/"
    "DURIrdntInfoService03/getUsjntTabooInfoList02"
)
OUTPUT = Path("data/dur/dur_api_raw.json")
PAGE_SIZE = 100


def parse_items(body):
    items = body.get("items", [])

    if isinstance(items, dict):
        items = items.get("item", [])

    if isinstance(items, dict):
        items = [items]

    if items is None:
        items = []

    if not isinstance(items, list):
        raise ValueError("DUR 응답 items 형식 오류")

    if any(not isinstance(row, dict) for row in items):
        raise ValueError("DUR 응답 항목 형식 오류")

    return items


def fetch_all():
    load_local_settings()

    key = os.environ.get("MFDS_API_KEY", "").strip()
    if not key:
        raise RuntimeError("MFDS_API_KEY가 설정되지 않았습니다.")

    all_rows = []
    page = 1
    expected_total = None

    with httpx.Client(timeout=30.0) as client:
        while True:
            response = client.get(
                URL,
                params={
                    "serviceKey": unquote(key),
                    "pageNo": page,
                    "numOfRows": PAGE_SIZE,
                    "type": "json",
                },
            )
            response.raise_for_status()

            payload = response.json()
            header = payload.get("header", {})
            body = payload.get("body", {})

            if str(header.get("resultCode")) not in {"00", "0", "0000"}:
                raise RuntimeError(
                    f"DUR API 오류: {header.get('resultMsg')}"
                )

            if not isinstance(body, dict):
                raise ValueError("DUR API body 형식 오류")

            total = int(body["totalCount"])
            current_page = int(body["pageNo"])
            rows = parse_items(body)

            if current_page != page:
                raise ValueError("DUR 페이지 번호 불일치")

            if expected_total is None:
                expected_total = total
            elif total != expected_total:
                raise ValueError("수집 중 DUR 전체 건수가 변경됐습니다.")

            remaining = expected_total - len(all_rows)
            if remaining < 0 or len(rows) != min(PAGE_SIZE, remaining):
                raise ValueError("DUR 페이지 자료가 누락되거나 중복됐습니다.")

            all_rows.extend(rows)
            print(f"페이지 {page}: {len(all_rows)}/{expected_total}")

            if len(all_rows) == expected_total:
                break

            page += 1

    result = {
        "source": "식약처 DUR 성분정보 병용금기 OpenAPI",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "total_count": expected_total,
        "items": all_rows,
    }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    # 모든 페이지가 정상 수집된 뒤에만 결과를 교체한다.
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=OUTPUT.parent,
            suffix=".tmp",
            delete=False,
        ) as temp:
            temp_path = Path(temp.name)
            json.dump(result, temp, ensure_ascii=False, indent=2)

        temp_path.replace(OUTPUT)
    finally:
        if temp_path is not None and temp_path.exists():
            temp_path.unlink()

    print(f"저장 완료: {OUTPUT}")
    print(f"전체 {len(all_rows)}건")


if __name__ == "__main__":
    fetch_all()
