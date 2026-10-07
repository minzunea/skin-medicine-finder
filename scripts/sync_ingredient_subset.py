"""정상 일반의약품 일부의 허가 상세와 주성분 원본을 대조해 DB를 만든다."""
import argparse
import csv
from datetime import date
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.config import load_local_settings
from scripts.collect_ingredients import collect, validate_response
from scripts.import_ingredients import build_database

BASE = 'https://apis.data.go.kr/1471000/DrugPrdtPrmsnInfoService08/'


def read_pages(directory, manifest):
    items = []
    for page in range(1, manifest['collected_pages'] + 1):
        payload = json.loads((directory / f'page-{page:05d}.json').read_text())
        _, page_items = validate_response(payload, page, manifest['numOfRows'])
        items.extend(page_items)
    return items


def normalize_name(value):
    return re.sub(r'\s+', '', value).casefold()


def map_ingredients(detail, rows, pages_complete):
    seq = str(detail['ITEM_SEQ'])
    material = detail.get('MATERIAL_NAME') or ''
    expected = {normalize_name(name) for name in re.findall(r'성분명\s*:\s*([^|;]+)', material)}
    if not expected or not pages_complete:
        complete = False
    else:
        complete = True
    observed = set()
    mapped = {}
    for row in rows:
        if str(row.get('ITEM_SEQ', '')) != seq:
            raise ValueError('주성분 응답 품목코드가 요청한 품목과 다릅니다.')
        code = (row.get('MTRAL_CODE') or '').strip()
        name = (row.get('MTRAL_NM') or '').strip()
        normalized = normalize_name(name)
        # 상세의 유효성분 목록에 없는 원료를 임의로 비교 자료에 포함하지 않는다.
        if not code or not name or normalized not in expected:
            complete = False
            continue
        observed.add(normalized)
        if code in mapped and mapped[code] != name:
            raise ValueError('동일 원료코드에 서로 다른 원료명이 있습니다.')
        mapped[code] = name
    complete = complete and observed == expected and bool(mapped)
    return [{'item_seq': seq, 'ingredient_code': code, 'ingredient_name': name}
            for code, name in sorted(mapped.items())], complete


def sync(terms, limit, raw_dir, output):
    load_local_settings()
    key = os.environ.get('MFDS_API_KEY', '')
    if not key:
        raise ValueError('인증키 설정이 없습니다.')
    selected = {}
    for term in terms:
        directory, manifest = collect(BASE + 'getDrugPrdtPrmsnDtlInq08', raw_dir, key, 100, 5, {'item_name': term})
        for drug in read_pages(directory, manifest):
            if drug.get('ETC_OTC_CODE') != '일반의약품' or drug.get('CANCEL_NAME') != '정상':
                continue
            if '수출' in (drug.get('ITEM_NAME') or ''):
                continue
            if not drug.get('ITEM_SEQ') or not drug.get('ITEM_NAME'):
                raise ValueError('허가 상세 식별정보가 없습니다.')
            if str(drug['ITEM_SEQ']) not in selected and len(selected) < limit:
                selected[str(drug['ITEM_SEQ'])] = drug
    if not selected:
        raise ValueError('정상 일반의약품 검색 결과가 없습니다.')
    drugs, ingredients, verification = [], [], []
    for seq, drug in selected.items():
        directory, manifest = collect(BASE + 'getDrugPrdtMcpnDtlInq08', raw_dir, key, 100, 5, {'Item_seq': seq})
        rows = read_pages(directory, manifest)
        mapped, complete = map_ingredients(drug, rows, manifest['pages_complete'])
        drugs.append({'item_seq': seq, 'name': drug['ITEM_NAME'].strip(), 'ingredients_complete': int(complete)})
        ingredients.extend(mapped)
        verification.append({'item_seq': seq, 'name': drug['ITEM_NAME'].strip(),
                             'raw_ingredient_rows': len(rows), 'distinct_ingredient_codes': len(mapped),
                             'complete': complete, 'method': '허가 상세 MATERIAL_NAME 성분명과 주성분 MTRAL_NM 공백·대소문자 정규화 대조',
                             'ingredient_manifest': str(directory / 'manifest.json')})
    normalized_dir = Path(raw_dir) / 'normalized'
    normalized_dir.mkdir(parents=True, exist_ok=True)
    for filename, rows, fields in [('drugs.csv', drugs, ['item_seq', 'name', 'ingredients_complete']),
                                    ('ingredients.csv', ingredients, ['item_seq', 'ingredient_code', 'ingredient_name'])]:
        with (normalized_dir / filename).open('w', encoding='utf-8', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    counts = build_database(normalized_dir / 'drugs.csv', normalized_dir / 'ingredients.csv', output,
                            '식약처 의약품 제품 허가정보08 · ' + '·'.join(terms) + f' 검색 중 일부 {len(drugs)}품목', date.today().isoformat())
    (normalized_dir / 'verification.json').write_text(json.dumps(verification, ensure_ascii=False, indent=2))
    return counts, verification


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--term', action='append', required=True)
    parser.add_argument('--limit', type=int, default=10)
    parser.add_argument('--raw-dir', default='data/raw/subset08')
    parser.add_argument('--output', default='data/ingredients.db')
    args = parser.parse_args()
    if not 1 <= args.limit <= 50:
        parser.error('limit는 1~50이어야 합니다.')
    try:
        counts, verification = sync(args.term, args.limit, args.raw_dir, args.output)
        print(json.dumps({'counts': counts, 'verification': verification}, ensure_ascii=False, indent=2))
    except (ValueError, OSError, KeyError, TypeError):
        parser.exit(1, '동기화 실패: 인증·응답 필드·품목 연결·완전성·원료코드 검증을 확인하세요.\n')
