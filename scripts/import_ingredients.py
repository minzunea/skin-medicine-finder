"""검증된 유효성분 CSV를 기능 전용 SQLite DB에 원자적으로 적재한다."""
import argparse
import csv
from datetime import date
import os
from pathlib import Path
import sqlite3
import tempfile

DRUG_COLUMNS = {'item_seq', 'name', 'ingredients_complete'}
INGREDIENT_COLUMNS = {'item_seq', 'ingredient_code', 'ingredient_name'}


def read_csv(path, columns):
    with Path(path).open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if not columns.issubset(set(reader.fieldnames or [])):
            raise ValueError('CSV 필수 열이 없습니다: ' + ', '.join(sorted(columns)))
        return [{key: (value or '').strip() for key, value in row.items() if key is not None} for row in reader]


def build_database(drugs_csv, ingredients_csv, output, source, as_of):
    if not source.strip():
        raise ValueError('출처를 입력하세요.')
    date.fromisoformat(as_of)
    drugs = read_csv(drugs_csv, DRUG_COLUMNS)
    ingredients = read_csv(ingredients_csv, INGREDIENT_COLUMNS)
    if not drugs:
        raise ValueError('품목 목록이 비어 있습니다.')
    names = {}
    for drug in drugs:
        if not drug['item_seq'] or not drug['name'] or drug['ingredients_complete'] not in ('0', '1'):
            raise ValueError('품목 식별정보 또는 완전성 값이 올바르지 않습니다.')
        if drug['item_seq'] in names:
            raise ValueError('품목코드가 중복됩니다.')
        names[drug['item_seq']] = drug['name']
    codes = {}
    pairs = set()
    owners = set()
    for ingredient in ingredients:
        seq, code, name = (ingredient[k] for k in ('item_seq', 'ingredient_code', 'ingredient_name'))
        if seq not in names or not code or not name:
            raise ValueError('유효성분 식별정보가 누락되었거나 품목 연결에 실패했습니다.')
        if (seq, code) in pairs:
            raise ValueError('품목별 원료코드가 중복됩니다.')
        if code in codes and codes[code] != name:
            raise ValueError('같은 원료코드의 성분명이 일치하지 않습니다.')
        codes[code] = name
        pairs.add((seq, code))
        owners.add(seq)
    if any(d['ingredients_complete'] == '1' and d['item_seq'] not in owners for d in drugs):
        raise ValueError('성분이 없는 품목을 확인 완료로 표시할 수 없습니다.')
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='ingredient-build-', suffix='.db', dir=output.parent)
    os.close(fd)
    try:
        with sqlite3.connect(temporary) as conn:
            conn.execute('PRAGMA foreign_keys = ON')
            conn.executescript(Path(__file__).with_name('ingredient_schema.sql').read_text())
            conn.executemany('INSERT INTO ingredient_drugs VALUES (?, ?, ?)', [(d['item_seq'], d['name'], int(d['ingredients_complete'])) for d in drugs])
            conn.executemany('INSERT INTO active_ingredients VALUES (?, ?, ?)', [(i['item_seq'], i['ingredient_code'], i['ingredient_name']) for i in ingredients])
            conn.execute('INSERT INTO ingredient_metadata VALUES (1, ?, ?)', (source.strip(), as_of))
            if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('DB 무결성 검증에 실패했습니다.')
        os.replace(temporary, output)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return {'drugs': len(drugs), 'ingredients': len(ingredients),
            'complete_drugs': sum(d['ingredients_complete'] == '1' for d in drugs)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--drugs', required=True)
    parser.add_argument('--ingredients', required=True)
    parser.add_argument('--output', default='data/ingredients.db')
    parser.add_argument('--source', required=True)
    parser.add_argument('--as-of', required=True)
    args = parser.parse_args()
    try:
        print(build_database(args.drugs, args.ingredients, args.output, args.source, args.as_of))
    except (ValueError, OSError, sqlite3.Error):
        parser.exit(1, '적재 실패: CSV 필수 열·식별정보·중복·완전성·출처·기준일을 확인하세요. 기존 DB는 유지합니다.\n')
