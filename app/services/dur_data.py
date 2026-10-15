"""검증 완료한 의약품-성분 매핑 및 DUR 관계 스냅샷 JSON 로더.

이 파일은 외부 API 응답을 추측해 해석하지 않는다. 공식 데이터 수집/변환 후
아래 명시된 스키마를 검증해 저장한 JSON을 사용한다.
"""
import json
import os
from dataclasses import dataclass
from pathlib import Path

class DataUnavailable(Exception):
    pass

@dataclass(frozen=True)
class Snapshot:
    source: str
    as_of: str
    mapping_complete: bool
    products: dict
    rules: list
    covered_codes: frozenset


def load_snapshot():
    location = os.getenv("DUR_SNAPSHOT_PATH", "").strip()
    if not location:
        raise DataUnavailable("DUR_SNAPSHOT_PATH가 설정되지 않았습니다. 실제 DUR 원천 자료를 아직 연결하지 않았습니다.")
    path = Path(location).expanduser()
    if not path.is_file():
        raise DataUnavailable("DUR 자료 파일을 찾을 수 없습니다.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise DataUnavailable("DUR 자료 파일을 해석할 수 없습니다.") from exc
    if not isinstance(data, dict) or not all(k in data for k in ("source", "as_of", "products", "rules", "covered_codes", "mapping_complete")):
        raise DataUnavailable("DUR 자료 메타데이터/필수 필드가 빠졌습니다.")
    if (not isinstance(data["source"], str) or not data["source"].strip()
            or not isinstance(data["as_of"], str) or not data["as_of"].strip()
            or not isinstance(data["products"], dict) or not isinstance(data["rules"], list)
            or not isinstance(data["covered_codes"], list)
            or not isinstance(data["mapping_complete"], bool)):
        raise DataUnavailable("DUR 자료 타입이 올바르지 않습니다.")
    for item_seq, product in data["products"].items():
        if not isinstance(item_seq, str) or not isinstance(product, dict) or not isinstance(product.get("ingredients"), list):
            raise DataUnavailable("품목-성분 매핑 자료가 올바르지 않습니다.")
        for ing in product["ingredients"]:
            if not isinstance(ing, dict) or not all(k in ing for k in ("code", "name", "amount", "unit", "basis")):
                raise DataUnavailable("성분의 코드/이름/함량/단위/기준단위가 누락되었습니다.")
    for rule in data["rules"]:
        if not isinstance(rule, dict) or not all(k in rule for k in ("left_code", "right_code", "reason", "conditions", "source", "as_of")):
            raise DataUnavailable("금기 규칙의 성분코드/사유/조건/출처/기준일이 누락되었습니다.")
    return Snapshot(source=data["source"], as_of=data["as_of"],
                    mapping_complete=data["mapping_complete"], products=data["products"],
                    rules=data["rules"], covered_codes=frozenset(map(str, data["covered_codes"])))
