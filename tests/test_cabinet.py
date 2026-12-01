import unittest

import httpx

from app.main import app


class CabinetPageTest(unittest.IsolatedAsyncioTestCase):
    async def test_page_renders_shell_without_server_state(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/cabinet")
        self.assertEqual(response.status_code, 200)
        self.assertIn("내 상비약함", response.text)
        # 목록은 서버가 채우지 않는다. cabinet.js가 브라우저의 localStorage에서 읽어 그린다.
        self.assertIn("localStorage", response.text)
        self.assertIn('id="cabinet-items"', response.text)
        # 등록/수정은 모달(배경 딤 처리)로 진행하며, 품목기준코드 없이도 이름만으로 등록할 수 있다.
        self.assertIn('id="cabinet-open-add"', response.text)
        self.assertIn('id="cabinet-modal-overlay"', response.text)
        self.assertIn('id="cabinet-modal-form"', response.text)
        # 품목기준코드가 있는 항목은 약 비교를 위해 선택할 수 있어야 한다(최대 선택 개수를 알아야 함).
        self.assertIn('id="cabinet-compare-bar"', response.text)
        self.assertIn("maxSelected = 5", response.text)
        self.assertNotIn("cabinet_items", response.text)

    async def test_navigation_links_to_cabinet_from_every_page(self):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            for path in ("/", "/photo", "/compare", "/cabinet"):
                response = await client.get(path)
                nav = response.text.split('aria-label="주요 메뉴"')[1].split("</nav>")[0]
                self.assertIn('href="/cabinet"', nav)


if __name__ == "__main__":
    unittest.main()
