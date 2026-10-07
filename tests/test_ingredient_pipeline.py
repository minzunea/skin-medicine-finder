import csv
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from scripts.collect_ingredients import collect, validate_response
from scripts.import_ingredients import build_database


def payload(total=3, page=1, rows=2, count=2):
    return {'header': {'resultCode': '00'}, 'body': {
        'pageNo': page, 'numOfRows': rows, 'totalCount': total,
        'items': [{'ITEM_SEQ': str(i)} for i in range(count)]}}


class PipelineTests(unittest.TestCase):
    def test_reject_api_failure_and_short_page(self):
        for response in ({'header': {'resultCode': '30'}}, payload(count=1)):
            with self.assertRaises(ValueError):
                validate_response(response, 1, 2)

    def test_cached_collection_partial_and_complete(self):
        endpoint = 'https://apis.data.go.kr/1471000/verifiedOperation'
        with tempfile.TemporaryDirectory() as directory:
            import hashlib
            target = Path(directory) / hashlib.sha256(f'{endpoint}|2'.encode()).hexdigest()[:16]
            target.mkdir()
            (target / 'page-00001.json').write_text(json.dumps(payload()))
            (target / 'page-00002.json').write_text(json.dumps(payload(page=2, count=1)))
            with patch('scripts.collect_ingredients.urlopen') as request:
                _, partial = collect(endpoint, directory, 'local-test-key', 2, 1)
                self.assertFalse(partial['pages_complete'])
                _, full = collect(endpoint, directory, 'local-test-key', 2, 2)
                self.assertTrue(full['pages_complete'])
                self.assertFalse(full['ingredients_verified'])
                request.assert_not_called()

    def test_wrong_host_and_no_key(self):
        for endpoint, key in [('https://example.com/api', 'key'), ('https://apis.data.go.kr/api', '')]:
            with self.assertRaises(ValueError):
                collect(endpoint, 'unused', key)

    def test_import_validates_and_preserves_previous_database(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            drugs = directory / 'drugs.csv'
            ingredients = directory / 'ingredients.csv'
            output = directory / 'ingredients.db'
            drugs.write_text('item_seq,name,ingredients_complete\nA,drug A,1\nB,drug B,0\n')
            ingredients.write_text('item_seq,ingredient_code,ingredient_name\nA,001,active\n')
            counts = build_database(drugs, ingredients, output, 'verified source', '2026-10-07')
            self.assertEqual(counts, {'drugs': 2, 'ingredients': 1, 'complete_drugs': 1})
            before = output.read_bytes()
            for bad_rows in ['UNKNOWN,001,active\n', 'A,001,active\nA,001,active\n', 'A,,active\n']:
                ingredients.write_text('item_seq,ingredient_code,ingredient_name\n' + bad_rows)
                with self.assertRaises(ValueError):
                    build_database(drugs, ingredients, output, 'verified source', '2026-10-07')
                self.assertEqual(output.read_bytes(), before)
            ingredients.write_text('item_seq,ingredient_code,ingredient_name\n')
            with self.assertRaises(ValueError):
                build_database(drugs, ingredients, output, 'verified source', '2026-10-07')


class MappingTests(unittest.TestCase):
    def test_deduplicates_layers_and_checks_full_composition(self):
        from scripts.sync_ingredient_subset import map_ingredients
        detail = {'ITEM_SEQ': 'A', 'MATERIAL_NAME': '성분명 : active|분량 : 1;성분명 : active|분량 : 2;성분명 : second|분량 : 1'}
        rows = [{'ITEM_SEQ': 'A', 'MTRAL_CODE': '001', 'MTRAL_NM': 'active'},
                {'ITEM_SEQ': 'A', 'MTRAL_CODE': '001', 'MTRAL_NM': 'active'},
                {'ITEM_SEQ': 'A', 'MTRAL_CODE': '002', 'MTRAL_NM': 'second'}]
        mapped, complete = map_ingredients(detail, rows, True)
        self.assertEqual(len(mapped), 2)
        self.assertTrue(complete)
        self.assertFalse(map_ingredients(detail, rows[:-1], True)[1])
        self.assertFalse(map_ingredients(detail, rows, False)[1])

    def test_excludes_unmatched_material_and_rejects_wrong_drug(self):
        from scripts.sync_ingredient_subset import map_ingredients
        detail = {'ITEM_SEQ': 'A', 'MATERIAL_NAME': '성분명 : active|분량 : 1'}
        rows = [{'ITEM_SEQ': 'A', 'MTRAL_CODE': '001', 'MTRAL_NM': 'active'},
                {'ITEM_SEQ': 'A', 'MTRAL_CODE': '002', 'MTRAL_NM': 'unmatched'}]
        mapped, complete = map_ingredients(detail, rows, True)
        self.assertEqual([i['ingredient_code'] for i in mapped], ['001'])
        self.assertFalse(complete)
        rows[0]['ITEM_SEQ'] = 'OTHER'
        with self.assertRaises(ValueError):
            map_ingredients(detail, rows, True)
