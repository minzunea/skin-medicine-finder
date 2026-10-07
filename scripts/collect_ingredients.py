"""공식 명세 확인 후 지정한 주성분 API 원본을 페이지별로 저장한다."""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode, urlsplit, unquote
from urllib.request import urlopen


def validate_response(payload, page, rows):
    response = payload.get('response', payload)
    header = response.get('header', {})
    if str(header.get('resultCode')) not in ('00', '0', '0000'):
        raise ValueError('API가 성공 응답을 반환하지 않았습니다. 인증·명세·호출 한도를 확인하세요.')
    body = response.get('body')
    if not isinstance(body, dict):
        raise ValueError('API 응답 body 형식이 예상과 다릅니다.')
    if int(body.get('pageNo', -1)) != page or int(body.get('numOfRows', -1)) != rows:
        raise ValueError('응답 페이지 번호 또는 페이지 크기가 요청과 다릅니다.')
    items = body.get('items', [])
    if isinstance(items, dict):
        items = items.get('item', [])
        if isinstance(items, dict):
            items = [items]
    if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
        raise ValueError('API 응답 items 형식이 예상과 다릅니다.')
    total = int(body['totalCount'])
    expected = min(rows, max(0, total - (page - 1) * rows))
    if len(items) != expected:
        raise ValueError('페이지 원본 건수가 totalCount와 일치하지 않습니다.')
    return total, items


def collect(endpoint, output, key, rows=100, max_pages=1, filters=None):
    filters = filters or {}
    if set(filters) - {"Item_seq", "Prduct", "item_name", "item_seq"}:
        raise ValueError("지원하지 않는 수집 필터입니다.")
    parsed = urlsplit(endpoint)
    if parsed.scheme != 'https' or parsed.hostname != 'apis.data.go.kr' or parsed.query or parsed.fragment:
        raise ValueError('endpoint는 쿼리 없는 공식 apis.data.go.kr HTTPS 오퍼레이션 URL이어야 합니다.')
    if not key:
        raise ValueError('MFDS_API_KEY 환경변수를 먼저 설정하세요.')
    if not 1 <= rows <= 100 or max_pages < 1:
        raise ValueError('rows는 1~100, max-pages는 1 이상이어야 합니다.')
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    fingerprint = f'{endpoint}|{rows}' + ('|' + urlencode(sorted(filters.items())) if filters else '')
    identity = hashlib.sha256(fingerprint.encode()).hexdigest()[:16]
    target = output / identity
    target.mkdir(exist_ok=True)
    total_count = None
    collected = 0
    for page in range(1, max_pages + 1):
        path = target / f'page-{page:05d}.json'
        if path.exists():
            payload = json.loads(path.read_text())
        else:
            query = urlencode({'serviceKey': unquote(key), 'pageNo': page, 'numOfRows': rows, 'type': 'json', **filters})
            # URL에 인증키가 들어가므로 예외와 요청 URL을 출력하지 않는다.
            try:
                with urlopen(endpoint + '?' + query, timeout=30) as response:
                    payload = json.load(response)
            except (URLError, TimeoutError, json.JSONDecodeError):
                raise ValueError('API 원본 수집에 실패했습니다. 인증·명세·네트워크 상태를 확인하세요.') from None
        total, items = validate_response(payload, page, rows)
        if total_count is not None and total != total_count:
            raise ValueError('수집 중 totalCount가 변경되었습니다. 새 원본 폴더에서 다시 수집하세요.')
        total_count = total
        if not path.exists():
            temporary = path.with_suffix('.tmp')
            temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
            temporary.replace(path)
        collected += len(items)
        if page * rows >= total:
            break
    manifest = {'endpoint': endpoint, 'filters': filters, 'collected_at': datetime.now(timezone.utc).isoformat(), 'numOfRows': rows, 'totalCount': total_count,
                'collected_rows': collected, 'collected_pages': page,
                'pages_complete': collected == total_count,
                'ingredients_verified': False}
    (target / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    return target, manifest


if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from app.config import load_local_settings
    load_local_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--endpoint', default=os.environ.get('MFDS_INGREDIENT_ENDPOINT') or 'https://apis.data.go.kr/1471000/DrugPrdtPrmsnInfoService08/getDrugPrdtMcpnDtlInq08')
    parser.add_argument('--item-seq', help='주성분 API의 Item_seq 필터')
    parser.add_argument('--out', default='data/raw/ingredients')
    parser.add_argument('--rows', type=int, default=100)
    parser.add_argument('--max-pages', type=int, default=1)
    args = parser.parse_args()
    if not args.endpoint:
        parser.error('공식 명세에서 확인한 --endpoint 또는 MFDS_INGREDIENT_ENDPOINT가 필요합니다.')
    try:
        target, manifest = collect(args.endpoint, args.out, os.environ.get('MFDS_API_KEY', ''), args.rows, args.max_pages, {"Item_seq": args.item_seq} if args.item_seq else None)
        print(json.dumps({'directory': str(target), **manifest}, ensure_ascii=False, indent=2))
    except (ValueError, OSError, KeyError, TypeError):
        parser.exit(1, '수집 실패: 인증·공식 명세·응답 형식·원본 건수를 확인하세요. 원본은 DB 완료 자료로 표시하지 않습니다.\n')
