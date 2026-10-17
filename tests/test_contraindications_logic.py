"""로컬 순수 함수 테스트 (실제 공식 DUR 근거를 검증하는 테스트가 아님)."""
import unittest
from app.features.contraindications import _check_item_seqs, evaluate
from app.services.dur_data import Snapshot


def snapshot():
    return Snapshot("테스트 가상 데이터", "2026-01-01", True, {
        "1": {"name": "복합제", "ingredients": [
            {"code": "A", "name": "A성분", "amount": 1, "unit": "mg", "basis": "1정당"},
            {"code": "C", "name": "C성분", "amount": 2, "unit": "mg", "basis": "1정당"}]},
        "2": {"name": "두 번째 약", "ingredients": [
            {"code": "B", "name": "B성분", "amount": 3, "unit": "mg", "basis": "1정당"}]},
        "3": {"name": "세 번째 약", "ingredients": [
            {"code": "D", "name": "D성분", "amount": None, "unit": None, "basis": None}]}
    }, [
        {"left_code": "A", "right_code": "B", "reason": "가상", "conditions": "", "source": "테스트", "as_of": "2026-01-01"},
        {"left_code": "B", "right_code": "A", "reason": "가상", "conditions": "", "source": "테스트", "as_of": "2026-01-01"}
    ], frozenset(("A", "B", "C", "D")))

class LogicTest(unittest.TestCase):
    def test_three_drugs_composite_and_dedup(self):
        r = evaluate(["1", "2", "3"], snapshot())
        self.assertTrue(r["found"])
        self.assertTrue(r["complete"])  # 금기 관계 조회 완료와 함량 확인은 구분
        self.assertTrue(r["dosage_limitations"])
        self.assertEqual(len(r["relations"]), 1)
        self.assertEqual(len(r["medicines"][0]["ingredients"]), 2)

    def test_missing_mapping_does_not_erase_finding(self):
        r = evaluate(["1", "2", "4"], snapshot())
        self.assertTrue(r["found"])
        self.assertFalse(r["complete"])

    def test_input(self):
        self.assertEqual(_check_item_seqs(["1", "1", "2"]), ["1", "2"])
        with self.assertRaises(ValueError):
            _check_item_seqs(["1"])
        with self.assertRaises(ValueError):
            _check_item_seqs(["1", "ABC"])

if __name__ == "__main__":
    unittest.main()
