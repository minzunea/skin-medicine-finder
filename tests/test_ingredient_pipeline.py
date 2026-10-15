import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from app.services.ingredient_data import IngredientSourceError, _request_items
from scripts.collect_ingredients import collect, validate_response


def payload(total=3, page=1, rows=2, count=2):
    return {"header": {"resultCode": "00"}, "body": {
        "pageNo": page,
        "numOfRows": rows,
        "totalCount": total,
        "items": [{"ITEM_SEQ": str(i)} for i in range(count)],
    }}


def api_response(data):
    return httpx.Response(200, request=httpx.Request("GET", "https://api.test"), json=data)


class CollectorTests(unittest.TestCase):
    def test_reject_api_failure_and_short_page(self):
        for response in ({"header": {"resultCode": "30"}}, payload(count=1)):
            with self.assertRaises(ValueError):
                validate_response(response, 1, 2)

    def test_cached_collection_partial_and_complete(self):
        endpoint = "https://apis.data.go.kr/1471000/verifiedOperation"
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / hashlib.sha256(f"{endpoint}|2".encode()).hexdigest()[:16]
            target.mkdir()
            (target / "page-00001.json").write_text(json.dumps(payload()))
            (target / "page-00002.json").write_text(json.dumps(payload(page=2, count=1)))
            with patch("scripts.collect_ingredients.urlopen") as request:
                _, partial = collect(endpoint, directory, "local-test-key", 2, 1)
                self.assertFalse(partial["pages_complete"])
                _, full = collect(endpoint, directory, "local-test-key", 2, 2)
                self.assertTrue(full["pages_complete"])
                request.assert_not_called()

    def test_wrong_host_and_no_key(self):
        for endpoint, key in [("https://example.com/api", "key"), ("https://apis.data.go.kr/api", "")]:
            with self.assertRaises(ValueError):
                collect(endpoint, "unused", key)


class RuntimeResponseTests(unittest.TestCase):
    def test_accepts_complete_exact_item_response(self):
        data = {"header": {"resultCode": "00"}, "body": {
            "totalCount": 1,
            "items": [{"ITEM_SEQ": "A", "MTRAL_CODE": "001", "MTRAL_NM": "active"}],
        }}
        with patch.dict(os.environ, {"MFDS_API_KEY": "decoded+key="}):
            with patch("app.services.ingredient_data.httpx.get", return_value=api_response(data)) as get:
                items = _request_items("https://apis.data.go.kr/test", "Item_seq", "A")
        self.assertEqual(items[0]["MTRAL_CODE"], "001")
        self.assertEqual(get.call_args.kwargs["params"]["serviceKey"], "decoded+key=")

    def test_no_data_is_distinct_from_malformed_or_error_response(self):
        no_data = {"header": {"resultCode": "03"}}
        malformed = {"header": {"resultCode": "00"}, "body": {"totalCount": 1, "items": []}}
        api_error = {"header": {"resultCode": "22"}}
        with patch.dict(os.environ, {"MFDS_API_KEY": "test"}):
            with patch("app.services.ingredient_data.httpx.get", return_value=api_response(no_data)):
                self.assertEqual(_request_items("https://apis.data.go.kr/test", "Item_seq", "A"), [])
            for response in (malformed, api_error):
                with self.subTest(response=response):
                    with patch("app.services.ingredient_data.httpx.get", return_value=api_response(response)):
                        with self.assertRaises(IngredientSourceError):
                            _request_items("https://apis.data.go.kr/test", "Item_seq", "A")


if __name__ == "__main__":
    unittest.main()
