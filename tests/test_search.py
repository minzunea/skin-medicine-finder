"""검색·상세조회 테스트.

표본 모드가 기본이고, API 경로는 가짜 응답으로 확인함 (네트워크 호출 없음).
"""
import unittest
from unittest.mock import patch

import httpx

from app.features import search
from app.main import app

# 표본 품목기준코드: 타이레놀정, 판콜에이
TYLENOL = "202106092"
PANKOL = "196800036"


def api_response(**kwargs):
    """request가 붙은 가짜 응답 (raise_for_status용)"""
    return httpx.Response(200, request=httpx.Request("GET", "http://api.test"), **kwargs)


class SearchRequests(unittest.IsolatedAsyncioTestCase):
    """표본 모드: 검색·선택·상세 화면 흐름."""

    async def asyncSetUp(self):
        # 로컬 .env와 무관하게 표본 모드 고정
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
        # 200 응답을 확인하고 본문만 돌려주는 헬퍼
        response = await self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return response.text

    # 이름 검색: 일치 품목만, 상세 링크 포함
    async def test_name_search_lists_matches_with_detail_links(self):
        body = await self.get("/?q=타이레놀&by=name")
        self.assertIn("타이레놀정500밀리그람", body)
        self.assertIn("어린이타이레놀산", body)
        self.assertIn(f"/drug/{TYLENOL}", body)
        self.assertNotIn("판콜에이내복액", body)

    async def test_compare_uses_at_most_max_selected_items(self):
        codes = [TYLENOL, PANKOL, "202106954", "202200407", "202200525", "202200658"]
        body = await self.get("/compare?" + "&".join(f"item_seq={code}" for code in codes))
        self.assertIn('<span class="compare-count">5</span>', body)
        self.assertNotIn("202200658", body)
        self.assertNotIn("약을 2〜5개 선택해 주세요", body)

    async def test_compare_shows_selected_names_and_runs_check_automatically(self):
        body = await self.get(f"/compare?item_seq={TYLENOL}&item_seq={PANKOL}")
        self.assertIn("타이레놀정500밀리그람", body)
        self.assertIn("판콜에이내복액", body)
        self.assertNotIn('id="compare-run"', body)
        self.assertIn("runCheck();", body)
        self.assertLess(body.index("동일성분 중복 확인"), body.index("병용금기 확인"))

    async def test_duplicate_fragment_shows_result_without_full_page(self):
        from app.services.ingredient_data import SAMPLE_DRUGS
        with patch("app.features.compare.fetch_selected_drugs", return_value=(
            {TYLENOL: SAMPLE_DRUGS[TYLENOL], PANKOL: SAMPLE_DRUGS[PANKOL]},
            {"sample": True, "issues": []},
        )):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
                response = await client.post("/compare/check", data={"item_seq": [TYLENOL, PANKOL]})
        body = response.json()["duplicates"]
        self.assertIn("아세트아미노펜", body)
        self.assertIn("같은 성분이 들어 있어요", body)
        self.assertIn("총 함량: 확인할 수 없음", body)
        self.assertNotIn("<!doctype html>", body)

    async def test_pagination_keeps_selected_medicine(self):
        drugs = [{"itemSeq": str(1000 + i), "itemName": f"제품{i}", "efcyQesitm": "습진"} for i in range(35)]
        with patch.object(search, "SAMPLE_DRUGS", drugs):
            first = await self.get("/?q=습진&by=symptom&item_seq=1000")
            second = await self.get("/?q=습진&by=symptom&item_seq=1000&page=2")
        self.assertIn("page=2", first)
        self.assertIn("제품30", second)
        self.assertNotIn('>제품1</a>', second)
        self.assertIn("item_seq=1000", second)

    # 증상 검색: 효능 필드 기준
    async def test_symptom_search_uses_efficacy_field(self):
        self.assertIn("두통", search.SAMPLE_DRUGS[0]["efcyQesitm"])
        body = await self.get("/?q=두통&by=symptom")
        self.assertIn("타이레놀정500밀리그람", body)
        # 이름 기준으로는 결과가 없어야 기준 전환이 동작한 것
        self.assertIn("검색 결과가 없습니다", await self.get("/?q=두통&by=name"))

    # 빈 검색어 / 결과 없음 / 첫 화면 안내
    async def test_blank_and_unknown_queries(self):
        self.assertIn("검색어를 입력해 주세요", await self.get("/?q="))
        self.assertIn("검색 결과가 없습니다", await self.get("/?q=존재하지않는약"))
        # 첫 화면엔 오류 없음
        first = await self.get("/")
        self.assertNotIn("검색어를 입력해 주세요", first)
        self.assertIn("비교할 약을 선택하세요", first)

    # 선택 목록 중복 제거와 상한(5개)
    async def test_selection_is_deduplicated_and_capped(self):
        body = await self.get(f"/?item_seq={TYLENOL}&item_seq={TYLENOL}")
        self.assertIn("선택한 약 (1/5)", body)

        over = "&".join(f"item_seq={PANKOL[:-1]}{i}" for i in range(search.MAX_SELECTED_ITEMS + 3))
        self.assertIn(f"선택한 약 ({search.MAX_SELECTED_ITEMS}/5)", await self.get(f"/?{over}"))

    # 검색 후에도 선택 유지, 비교 링크로 전달
    async def test_selection_survives_search_and_reaches_compare(self):
        body = await self.get(f"/?q=타이레놀&item_seq={TYLENOL}&item_seq={PANKOL}")
        self.assertIn("선택됨", body)
        # 비교 링크는 반복 item_seq 형식 유지
        self.assertIn(f"/compare?item_seq={TYLENOL}&amp;item_seq={PANKOL}", body)
        # 검색 폼도 선택 유지
        self.assertIn(f'name="item_seq" value="{TYLENOL}"', body)

    # 상세 화면 섹션, 추가 링크, 없는 코드 안내
    async def test_detail_shows_sections_and_select_link(self):
        body = await self.get(f"/drug/{PANKOL}")
        self.assertIn("판콜에이내복액", body)
        for label in ("효능", "용법", "보관법"):
            self.assertIn(label, body)
        self.assertIn(f'name="item_seq" value="{PANKOL}"', body)
        self.assertIn('id="detail-select"', body)
        self.assertIn('id="detail-selected-list"', body)
        self.assertIn("찾지 못했습니다", await self.get("/drug/999999999"))

    # 없는 코드는 표시만 하고 캐시 안 함
    async def test_unknown_codes_are_shown_but_not_cached(self):
        # 임의 코드가 캐시에 쌓이면 안 됨
        for n in range(20):
            body = await self.get(f"/?item_seq=rubbish{n}")
            self.assertIn(f"rubbish{n}", body)
        self.assertEqual(search._names, {})

        # 확인된 품목만 캐시
        await self.get(f"/?item_seq={PANKOL}")
        self.assertEqual(search._names, {PANKOL: "판콜에이내복액"})

    # 이미 선택된 약은 해제 링크만 노출
    async def test_detail_offers_removal_when_already_selected(self):
        body = await self.get(f"/drug/{PANKOL}?item_seq={PANKOL}")
        self.assertIn("선택 해제", body)
        self.assertRegex(body, r'id="detail-select"[^>]*>선택 해제</button>')

    async def test_detail_page_top_nav_keeps_selection(self):
        # 상세 화면 본문의 "검색으로 돌아가기"뿐 아니라 상단 nav의 "약 검색" 메뉴도
        # 선택한 item_seq 목록을 유지해야 합니다.
        body = await self.get(f"/drug/{PANKOL}?item_seq={TYLENOL}&item_seq={PANKOL}")
        nav_section = body.split('aria-label="주요 메뉴"')[1].split("</nav>")[0]
        self.assertIn(f"item_seq={TYLENOL}", nav_section)
        self.assertIn(f"item_seq={PANKOL}", nav_section)


class ApiFailures(unittest.IsolatedAsyncioTestCase):
    """키가 있을 때의 실패 경로 (빈 결과로 보이면 안 됨)."""

    async def asyncSetUp(self):
        # 키 있는 상태(API 경로)로 고정
        self.key = patch.object(search, "api_key", return_value="test-key")
        self.key.start()
        self.addCleanup(self.key.stop)
        search._names.clear()
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        )
        self.addCleanup(self.client.aclose)

    # API 호출을 예외로 대체해 오류 안내 확인
    async def assert_error(self, exception, expected):
        with patch.object(search.httpx, "get", side_effect=exception):
            response = await self.client.get("/?q=타이레놀")
        self.assertEqual(response.status_code, 200)
        self.assertIn(expected, response.text)
        self.assertNotIn("검색 결과가 없습니다", response.text)

    # 타임아웃·연결 오류 안내
    async def test_timeout_and_transport_errors_are_reported(self):
        await self.assert_error(httpx.TimeoutException("timeout"), "조회가 지연되고 있습니다")
        await self.assert_error(httpx.ConnectError("down"), "불러오지 못했습니다")

    # JSON이 아닌 응답 처리
    async def test_non_json_response_is_reported(self):
        # 인증 실패·한도 초과는 XML로 옴
        xml = api_response(text="<OpenAPI_ServiceResponse>SERVICE_KEY_IS_NOT_REGISTERED")
        with patch.object(search.httpx, "get", return_value=xml):
            response = await self.client.get("/?q=타이레놀")
        self.assertIn("불러오지 못했습니다", response.text)

    # 성공 응답의 이름 캐시 (추가 호출 1회 이내)
    async def test_successful_response_caches_names_for_selection(self):
        payload = {"header": {"resultCode": "00"}, "body": {"totalCount": 1, "items": [
            {"itemSeq": TYLENOL, "itemName": "타이레놀정500밀리그람(아세트아미노펜)", "entpName": "켄뷰코리아판매유한회사"},
        ]}}
        with patch.object(search.httpx, "get", return_value=api_response(json=payload)) as get:
            body = await self.client.get("/?q=타이레놀")
            # 캐시 덕에 추가 조회 없음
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
        # body.items가 목록이 아니거나 필수 필드가 없는 경우.
        # 과거엔 아래에서 바로 KeyError/TypeError로 500이 났습니다.
        for payload in (
            {"header": {"resultCode": "00"}, "body": {"items": "타이레놀"}},
            {"header": {"resultCode": "00"}, "body": {"items": [{"itemName": "이름만 있음"}]}},
            {"header": {"resultCode": "00"}, "body": {"items": [{"itemSeq": TYLENOL}]}},
            {"header": {"resultCode": "00"}},
        ):
            with self.subTest(payload=payload):
                with patch.object(search.httpx, "get", return_value=api_response(json=payload)):
                    response = await self.client.get("/?q=타이레놀")
                self.assertEqual(response.status_code, 200)
                self.assertIn("불러오지 못했습니다", response.text)

    # 키 두 형태 모두 인코딩되어 전달
    async def test_both_key_forms_reach_the_api_encoded(self):
        # Decoding/Encoding 키 모두 인코딩되어 전달돼야 함
        for form, key in (("Decoding", "ab+cd="), ("Encoding", "ab%2Bcd%3D")):
            with self.subTest(form=form):
                with patch.object(search, "api_key", return_value=key):
                    with patch.object(search.httpx, "get", return_value=api_response(json={"body": {}})) as get:
                        await self.client.get("/?q=타이레놀")
                self.assertIn("serviceKey=ab%2Bcd%3D", str(get.call_args.args[0]))


if __name__ == "__main__":
    unittest.main()
