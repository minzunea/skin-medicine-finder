"""검색·상세조회 테스트.

인증키 없이도 돌도록 표본 모드를 기본으로 쓰고, 실제 API 경로는 응답을 대신 넣어 확인합니다.
네트워크를 호출하지 않습니다.
"""
import unittest
from unittest.mock import patch

import httpx

from app.features import search
from app.main import app

TYLENOL = "202106092"
PANKOL = "196800036"


def api_response(**kwargs):
    """raise_for_status()가 동작하도록 request를 붙인 응답을 만듭니다."""
    return httpx.Response(200, request=httpx.Request("GET", "http://api.test"), **kwargs)


class SearchRequests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # 표본 모드로 고정합니다. 개발자 로컬의 .env 유무가 결과를 바꾸지 않게 합니다.
        self.key = patch.object(search, "api_key", return_value=None)
        self.key.start()
        self.addCleanup(self.key.stop)
        search._names.clear()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        )
        self.addCleanup(self.client.aclose)

    async def get(self, url):
        response = await self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return response.text

    async def test_name_search_lists_matches_with_detail_links(self):
        body = await self.get("/?q=타이레놀&by=name")
        self.assertIn("타이레놀정500밀리그람", body)
        self.assertIn("어린이타이레놀산", body)
        self.assertIn(f"/drug/{TYLENOL}", body)
        self.assertNotIn("판콜에이내복액", body)

    async def test_symptom_search_uses_efficacy_field(self):
        self.assertIn("두통", search.SAMPLE_DRUGS[0]["efcyQesitm"])
        body = await self.get("/?q=두통&by=symptom")
        self.assertIn("타이레놀정500밀리그람", body)
        # 같은 검색어를 이름 기준으로 쓰면 결과가 없어야 기준 전환이 실제로 동작한 것입니다.
        self.assertIn("검색 결과가 없습니다", await self.get("/?q=두통&by=name"))

    async def test_blank_and_unknown_queries(self):
        self.assertIn("검색어를 입력해 주세요", await self.get("/?q="))
        self.assertIn("검색 결과가 없습니다", await self.get("/?q=존재하지않는약"))
        # 검색 전 첫 화면에는 오류도 결과 안내도 없습니다.
        first = await self.get("/")
        self.assertNotIn("검색어를 입력해 주세요", first)
        self.assertIn("비교할 약을 선택하세요", first)

    async def test_selection_is_deduplicated_and_capped(self):
        body = await self.get(f"/?item_seq={TYLENOL}&item_seq={TYLENOL}")
        self.assertIn("선택한 약 (1/5)", body)

        over = "&".join(f"item_seq={PANKOL[:-1]}{i}" for i in range(search.MAX_SELECTED_ITEMS + 3))
        self.assertIn(f"선택한 약 ({search.MAX_SELECTED_ITEMS}/5)", await self.get(f"/?{over}"))

    async def test_selection_survives_search_and_reaches_compare(self):
        body = await self.get(f"/?q=타이레놀&item_seq={TYLENOL}&item_seq={PANKOL}")
        self.assertIn("선택됨", body)
        # 비교 링크는 반복 item_seq 계약을 그대로 넘겨야 합니다.
        self.assertIn(f"/compare?item_seq={TYLENOL}&amp;item_seq={PANKOL}", body)
        # 검색 폼도 선택 상태를 잃지 않습니다.
        self.assertIn(f'name="item_seq" value="{TYLENOL}"', body)

    async def test_detail_shows_sections_and_select_link(self):
        body = await self.get(f"/drug/{PANKOL}")
        self.assertIn("판콜에이내복액", body)
        for label in ("효능", "용법", "보관법"):
            self.assertIn(label, body)
        self.assertIn(f"/?item_seq={PANKOL}", body)
        self.assertIn("찾지 못했습니다", await self.get("/drug/999999999"))

    async def test_unknown_codes_are_shown_but_not_cached(self):
        # URL의 item_seq는 사용자가 보내는 값이므로, 없는 코드가 이름 캐시에 쌓이면 안 됩니다.
        for n in range(20):
            body = await self.get(f"/?item_seq=rubbish{n}")
            self.assertIn(f"rubbish{n}", body)
        self.assertEqual(search._names, {})

        # 확인된 품목은 캐시합니다.
        await self.get(f"/?item_seq={PANKOL}")
        self.assertEqual(search._names, {PANKOL: "판콜에이내복액"})

    async def test_detail_offers_removal_when_already_selected(self):
        body = await self.get(f"/drug/{PANKOL}?item_seq={PANKOL}")
        self.assertIn("선택 해제", body)
        self.assertNotIn("비교 목록에 추가", body)

    async def test_detail_page_top_nav_keeps_selection(self):
        # 상세 화면 본문의 "검색으로 돌아가기"뿐 아니라 상단 nav의 "약 검색" 메뉴도
        # 선택한 item_seq 목록을 유지해야 합니다.
        body = await self.get(f"/drug/{PANKOL}?item_seq={TYLENOL}&item_seq={PANKOL}")
        nav_section = body.split('aria-label="주요 메뉴"')[1].split("</nav>")[0]
        self.assertIn(f"item_seq={TYLENOL}", nav_section)
        self.assertIn(f"item_seq={PANKOL}", nav_section)


class ApiFailures(unittest.IsolatedAsyncioTestCase):
    """인증키가 있을 때의 실패 경로. 실패를 빈 결과로 보여주지 않아야 합니다."""

    async def asyncSetUp(self):
        self.key = patch.object(search, "api_key", return_value="test-key")
        self.key.start()
        self.addCleanup(self.key.stop)
        search._names.clear()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        )
        self.addCleanup(self.client.aclose)

    async def assert_error(self, exception, expected):
        with patch.object(search.httpx, "get", side_effect=exception):
            response = await self.client.get("/?q=타이레놀")
        self.assertEqual(response.status_code, 200)
        self.assertIn(expected, response.text)
        self.assertNotIn("검색 결과가 없습니다", response.text)

    async def test_timeout_and_transport_errors_are_reported(self):
        await self.assert_error(httpx.TimeoutException("timeout"), "조회가 지연되고 있습니다")
        await self.assert_error(httpx.ConnectError("down"), "불러오지 못했습니다")

    async def test_non_json_response_is_reported(self):
        # 인증 실패·한도 초과는 JSON 대신 XML로 돌아옵니다.
        xml = api_response(text="<OpenAPI_ServiceResponse>SERVICE_KEY_IS_NOT_REGISTERED")
        with patch.object(search.httpx, "get", return_value=xml):
            response = await self.client.get("/?q=타이레놀")
        self.assertIn("불러오지 못했습니다", response.text)

    async def test_successful_response_caches_names_for_selection(self):
        payload = {"header": {"resultCode": "00"}, "body": {"totalCount": 1, "items": [
            {"itemSeq": TYLENOL, "itemName": "타이레놀정500밀리그람(아세트아미노펜)", "entpName": "켄뷰코리아판매유한회사"},
        ]}}
        with patch.object(search.httpx, "get", return_value=api_response(json=payload)) as get:
            body = await self.client.get("/?q=타이레놀")
            # 검색에서 이름을 봤으므로 선택 목록 표시에 추가 조회가 없어야 합니다.
            await self.client.get(f"/?item_seq={TYLENOL}")
        self.assertIn("타이레놀정500밀리그람", body.text)
        self.assertEqual(get.call_count, 1)

    async def test_nodata_result_code_is_an_empty_result_not_an_error(self):
        # resultCode 03(NODATA_ERROR)은 "조건에 맞는 데이터 없음"이라는 정상 응답입니다.
        payload = {"header": {"resultCode": "03", "resultMsg": "NODATA_ERROR"}}
        with patch.object(search.httpx, "get", return_value=api_response(json=payload)):
            response = await self.client.get("/?q=존재하지않는성분명")
        self.assertIn("검색 결과가 없습니다", response.text)
        self.assertNotIn("불러오지 못했습니다", response.text)

    async def test_json_error_result_code_is_reported_not_shown_as_empty(self):
        # HTTP 200 + JSON이지만 resultCode가 00/03이 아닌 실패 응답.
        # 과거엔 items가 없다는 이유만으로 "검색 결과 0건"으로 표시됐습니다.
        payload = {"header": {"resultCode": "22", "resultMsg": "LIMITED_NUMBER_OF_SERVICE_REQUESTS_EXCEEDS_ERROR"}}
        with patch.object(search.httpx, "get", return_value=api_response(json=payload)):
            response = await self.client.get("/?q=타이레놀")
        self.assertEqual(response.status_code, 200)
        self.assertIn("불러오지 못했습니다", response.text)
        self.assertNotIn("검색 결과가 없습니다", response.text)

    async def test_malformed_body_structure_is_reported_not_a_500(self):
        # body.items가 목록이 아니거나 항목에 itemSeq가 없는 경우.
        # 과거엔 아래에서 바로 KeyError/TypeError로 500이 났습니다.
        for payload in (
            {"header": {"resultCode": "00"}, "body": {"items": "타이레놀"}},
            {"header": {"resultCode": "00"}, "body": {"items": [{"itemName": "이름만 있음"}]}},
            {"header": {"resultCode": "00"}},
        ):
            with self.subTest(payload=payload):
                with patch.object(search.httpx, "get", return_value=api_response(json=payload)):
                    response = await self.client.get("/?q=타이레놀")
                self.assertEqual(response.status_code, 200)
                self.assertIn("불러오지 못했습니다", response.text)

    async def test_both_key_forms_reach_the_api_encoded(self):
        # README는 Decoding 키를 넣으라고 안내하고, 포털은 Encoding 키도 같이 제공합니다.
        # 같은 .env 값을 수집 스크립트와 공유하므로 두 형태 모두 동작해야 합니다.
        for form, key in (("Decoding", "ab+cd="), ("Encoding", "ab%2Bcd%3D")):
            with self.subTest(form=form):
                with patch.object(search, "api_key", return_value=key):
                    with patch.object(search.httpx, "get", return_value=api_response(json={"body": {}})) as get:
                        await self.client.get("/?q=타이레놀")
                self.assertIn("serviceKey=ab%2Bcd%3D", str(get.call_args.args[0]))


if __name__ == "__main__":
    unittest.main()
