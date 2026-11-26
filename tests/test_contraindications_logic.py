"""약 비교 입력 검증 테스트."""
import unittest
from app.features.compare import _check_item_seqs


class LogicTest(unittest.TestCase):
    def test_input(self):
        self.assertEqual(_check_item_seqs(["1", "1", "2"]), ["1", "2"])
        with self.assertRaises(ValueError):
            _check_item_seqs(["1"])
        with self.assertRaises(ValueError):
            _check_item_seqs(["1", "ABC"])

if __name__ == "__main__":
    unittest.main()
