import unittest

from scripts.verify_nedrug import parse_page, quantity


class NedrugVerificationTests(unittest.TestCase):
    def test_reads_visible_ingredients_and_preserves_layer_rows(self):
        html = '''<table><caption>의약품정보 - 기본정보</caption>
          <tr><th>제품명</th><td>검증 품목</td></tr>
          <tr><th>품목기준코드</th><td>A</td></tr>
          <tr><th>전문/일반</th><td>일반의약품</td></tr></table>
          <table><caption>원료약품 및 분량 - 유효성분</caption>
          <tr><th>순번</th><th>성분명</th><th>분량</th><th>단위</th></tr>
          <tr><script>var aasda = {"ingrCode":"001","ingrName":"성분 가"};</script>
          <td>1</td><td>성분 가</td><td>500.00</td><td>밀리그램</td></tr>
          <tr><script>var aasda = {"ingrCode":"001","ingrName":"성분 가"};</script>
          <td>2</td><td>성분 가</td><td>325</td><td>밀리그램</td></tr></table>
          <h3>첨가제 : 첨가물</h3><table><caption>다른 표</caption><tr><td>첨가물</td></tr></table>'''
        basic, ingredients = parse_page(html)
        self.assertEqual(basic['품목기준코드'], 'A')
        self.assertEqual(len(ingredients), 2)
        self.assertEqual([i['code'] for i in ingredients], ['001', '001'])
        self.assertTrue(all(i['embedded_name_matches_visible'] for i in ingredients))
        self.assertEqual(quantity('500.00'), quantity('500'))

    def test_missing_public_table_is_not_verified(self):
        with self.assertRaises(ValueError):
            parse_page('<html>조회할 수 없습니다.</html>')
