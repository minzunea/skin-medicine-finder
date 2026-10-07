"""로컬 표본 DB·API 원본을 의약품안전나라 공개 상세 페이지와 대조한다."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sqlite3
from urllib.request import urlopen


class Tables(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tables = []
        self.table = None
        self.row = None
        self.cell = None
        self.script = None
        self.caption = False

    def handle_starttag(self, tag, attrs):
        if tag == 'table':
            self.table = {'caption': '', 'rows': []}
        elif self.table is not None:
            if tag == 'caption': self.caption = True
            elif tag == 'tr': self.row = {'cells': [], 'data': []}
            elif tag in ('td', 'th') and self.row is not None: self.cell = ''
            elif tag == 'script': self.script = ''

    def handle_data(self, value):
        if self.script is not None: self.script += value
        elif self.cell is not None: self.cell += value
        elif self.caption and self.table is not None: self.table['caption'] += value

    def handle_endtag(self, tag):
        if tag == 'script' and self.script is not None:
            if self.row is not None:
                for raw in re.findall(r'var aasda\s*=\s*(\{.*?\});', self.script, re.S):
                    try: self.row['data'].append(json.loads(raw))
                    except json.JSONDecodeError: pass
            self.script = None
        elif tag in ('td', 'th') and self.cell is not None:
            self.row['cells'].append(' '.join(self.cell.split()))
            self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.table['rows'].append(self.row)
            self.row = None
        elif tag == 'caption': self.caption = False
        elif tag == 'table' and self.table is not None:
            self.tables.append(self.table)
            self.table = None


def normalized(value):
    return re.sub(r'\s+', '', str(value or '')).casefold()


def quantity(value):
    try: return str(Decimal(str(value).replace(',', '').strip()).normalize())
    except InvalidOperation: return normalized(value)


def parse_page(html):
    parser = Tables()
    parser.feed(html)
    basic, ingredients = {}, []
    for table in parser.tables:
        if '의약품정보 -' in table['caption']:
            basic.update({r['cells'][0]: r['cells'][1] for r in table['rows'] if len(r['cells']) >= 2})
        if '원료약품 및 분량 -' in table['caption']:
            for row in table['rows']:
                cells = row['cells']
                if len(cells) < 4 or cells[0] == '순번': continue
                data = row['data'][0] if len(row['data']) == 1 else {}
                ingredients.append({'name': cells[1], 'quantity': cells[2], 'unit': cells[3],
                                    'code': data.get('ingrCode'),
                                    'embedded_name_matches_visible': normalized(data.get('ingrName')) == normalized(cells[1])})
    if not basic.get('품목기준코드') or not ingredients:
        raise ValueError('공개 페이지의 기본정보 또는 유효성분 표를 확인하지 못했습니다.')
    return basic, ingredients


def verify_one(drug, conn, raw_dir, from_saved_html=False):
    seq = drug['item_seq']
    source = 'https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq=' + seq
    record = {'item_seq': seq, 'name': drug['name'], 'source_url': source,
              'checked_at': datetime.now(timezone.utc).isoformat(), 'status': 'unverified'}
    try:
        raw_path = raw_dir / (seq + '.html')
        if from_saved_html:
            html = raw_path.read_text()
            record['retrieval'] = 'saved-html'
        else:
            with urlopen(source, timeout=30) as response:
                html = response.read().decode('utf-8')
                record['resolved_url'] = response.url
            raw_path.write_text(html)
            record['retrieval'] = 'fresh-http'
        record['page_retrieved_at'] = datetime.fromtimestamp(raw_path.stat().st_mtime, timezone.utc).isoformat()
        record['html_sha256'] = hashlib.sha256(html.encode()).hexdigest()
        basic, ingredients = parse_page(html)
        db_rows = conn.execute('SELECT ingredient_code, ingredient_name FROM active_ingredients WHERE item_seq = ? ORDER BY ingredient_code', (seq,)).fetchall()
        manifest_path = Path(drug['ingredient_manifest'])
        manifest = json.loads(manifest_path.read_text())
        api_rows = []
        for page in range(1, manifest['collected_pages'] + 1):
            payload = json.loads((manifest_path.parent / f'page-{page:05d}.json').read_text())
            api_rows.extend(payload.get('response', payload)['body'].get('items', []))
        page_codes = {(i['code'], normalized(i['name'])) for i in ingredients}
        api_values = Counter((i.get('MTRAL_CODE'), normalized(i.get('MTRAL_NM')), quantity(i.get('QNT')), normalized(i.get('INGD_UNIT_CD'))) for i in api_rows)
        page_values = Counter((i['code'], normalized(i['name']), quantity(i['quantity']), normalized(i['unit'])) for i in ingredients)
        api_identity = Counter((i.get('MTRAL_CODE'), normalized(i.get('MTRAL_NM')), normalized(i.get('INGD_UNIT_CD'))) for i in api_rows)
        page_identity = Counter((i['code'], normalized(i['name']), normalized(i['unit'])) for i in ingredients)
        composition_checks = {
            'item_seq': basic.get('품목기준코드') == seq,
            'product_name': normalized(basic.get('제품명')) == normalized(drug['name']),
            'otc': basic.get('전문/일반') == '일반의약품',
            'db_codes_and_names': page_codes == {(code, normalized(name)) for code, name in db_rows},
            'page_embedded_codes_match_visible_names': all(i['code'] and i['embedded_name_matches_visible'] for i in ingredients),
            'api_ingredient_and_unit_rows': api_identity == page_identity,
        }
        record.update(status='verified' if all(composition_checks.values()) else 'mismatch', checks=composition_checks,
                      quantity_status='verified' if api_values == page_values else 'unverified',
                      quantity_note='' if api_values == page_values else 'API QNT 누락 또는 공개 페이지 분량 행과의 표현 차이. 함량 판정에 사용하지 않음.',
                      api_quantity_rows=[{'code': i.get('MTRAL_CODE'), 'name': i.get('MTRAL_NM'), 'quantity': i.get('QNT'), 'unit': i.get('INGD_UNIT_CD')} for i in api_rows],
                      page_ingredients=ingredients, db_ingredient_count=len(db_rows), api_row_count=len(api_rows))
    except Exception as error:
        # 키 없는 공개 URL만 사용하며 응답 실패는 미검증으로 남긴다.
        record['error_type'] = type(error).__name__
    return record


def verify(db_path, api_verification, raw_dir, output, from_saved_html=False):
    drugs = json.loads(Path(api_verification).read_text())
    raw_dir = Path(raw_dir)
    raw_dir.mkdir(parents=True, exist_ok=True)
    records = []
    with sqlite3.connect(Path(db_path).resolve().as_uri() + '?mode=ro', uri=True) as conn:
        for drug in drugs:
            record = verify_one(drug, conn, raw_dir, from_saved_html)
            records.append(record)
            print(drug['item_seq'], record['status'], flush=True)
    report = {'method': '공개 상세 HTML의 기본정보·유효성분 표와 로컬 DB/API 원본 대조. 원료코드는 표 행에 포함된 페이지 데이터에서 확인.',
              'scope': '현재 로컬 표본 10품목; 전체 자료 검증·의학적 안전성 검증 아님',
              'verified_scope': '품목코드·제품명·일반의약품 여부·유효성분명·원료코드·원료 행 단위. 함량은 별도 상태로 기록.',
              'summary': {'composition': dict(Counter(record['status'] for record in records)),
                          'quantity': dict(Counter(record.get('quantity_status', 'unverified') for record in records))}, 'records': records}
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', default='data/ingredients.db')
    parser.add_argument('--api-verification', default='data/raw/subset08/normalized/verification.json')
    parser.add_argument('--raw-dir', default='data/raw/nedrug')
    parser.add_argument('--output', default='docs/ingredient-verification.json')
    parser.add_argument('--from-saved-html', action='store_true', help='앞서 저장한 공개 페이지 HTML을 재분석; 신규 조회 아님')
    args = parser.parse_args()
    report = verify(args.db, args.api_verification, args.raw_dir, args.output, args.from_saved_html)
    print(json.dumps(report['summary'], ensure_ascii=False))
    raise SystemExit(0 if all(r['status'] == 'verified' for r in report['records']) else 1)
