# DUR 2025 CSV 변환 및 연결

## 파일 배치
- `scripts/build_dur_snapshot.py`: CP949 CSV를 JSON으로 변환 (커밋 가능)
- `data/dur/dur_snapshot.json`: 제공 CSV를 변환한 결과 (로컬 테스트용; 팀 합의 전 원천/변환 데이터를 Git에 커밋하지 않는 것을 권장)
- `app/features/contraindications.py`: `ingredients_complete=false`라면 검사 미완료
- `app/templates/compare/contraindications.html`: `result["items"]` 템플릿 오류 수정
- `tests/test_dur_csv_conversion.py`: 변환기 유닛 테스트

## 명령어 (PowerShell, 저장소 루트에서)
```powershell
python scripts/build_dur_snapshot.py --input "DUR품목 누적데이터(병용금기)(2025년).csv" --output "data/dur/dur_snapshot.json"
$env:DUR_SNAPSHOT_PATH=(Resolve-Path .\data\dur\dur_snapshot.json).Path
python -m unittest discover -s tests -v
python -m uvicorn app.main:app --reload --port 8000
```
원천 CSV를 저장소 루트에 넣지 않아도 됨. `--input`에 다운로드 파일의 절대경로를 전달해도 됨.
PowerShell 세션을 새로 열면 `$env:DUR_SNAPSHOT_PATH`를 다시 설정해야 함.
`.env`를 쓰려면 `app/config.py`의 허용 변수 목록에 `DUR_SNAPSHOT_PATH` 추가 + `load_snapshot()` 실행 전 설정 로딩 필요.

**테스트 주소 (실제 데이터에 수록된 품목, 복용 안내가 아님)**:
`http://127.0.0.1:8000/compare?item_seq=200806769&item_seq=198501028`

검사를 누르면 아시트레틴(`D000019`)과 미노사이클린(`D000127`) 관계를 찾을 수 있으나,
품목 성분의 완전성/적용 조건/기준 시점 검증이 부족하여 검사 완료는 `아니요`여야 함.

## CSV 데이터의 범위 및 주의
- 확인된 파일: 47,061행, 5,732개 품목기준코드, 595개 고유 성분쌍. 조건/고시일 구분 규칙 619개.
- `INGR_CODE`: 해당 품목의 기준 성분으로 관측.
- `MIX_INGR`: 추가 성분코드 일부가 보임. **전체 복합제 성분 목록을 보장하지 않음**.
- `MIXTURE_INGR_CODE`: 병용금기 상대 성분, 해당 `ITEM_SEQ` 제품의 함유 성분이라고 간주하면 안 됨.
- `REMARK`: 일부 적용 조건/제외 상황. 빈 값은 조건 미확인으로 둠.
- `NOTIFICATION_DATE`: 각 행 고시 날짜이지 파일 생성/최신 기준일이 아님.
- CSV엔 함량·단위·기준단위와 개별 금기 기전 설명이 없음. 0이나 추측한 값을 넣지 말 것.
- 2025년 파일명과 달리 `NOTIFICATION_DATE` 최대값은 2020-07-10으로 관측됨. 원천 추출 기준일과 최신성을 포털에서 별도 확인해야 함.
- `mapping_complete=false`, `covered_codes=[]`, `ingredients_complete=false`를 의도적으로 유지함.
- 로컬 스냅샷 기반 검사에서 발견된 관계는 참고 가능한 후보이며, 자료의 제품/제형 적용범위를 추가 검증하기 전 임상적 확정 판정이 아님.

## 남은 작업
1. 전체 품목별 허가 주성분 원장에서 각 `item_seq`의 성분코드·함량·단위·기준 단위 확보.
2. 허가 주성분코드와 DUR `D...` 코드의 정확한 매핑 구축/검증. 매핑되지 않는 항목 별도 저장.
3. DUR 원천의 수록 범위 및 2025년 자료 정확한 추출 기준일/갱신 자료 확인.
4. 품목·제형·용량/시간 조건이 필요한 관계는 확정 여부를 별도로 표현.
5. 공통 `ingredient_data.py` 필드 연동과 화면 독립 결과 유지 확인.
6. 공식 근거(특정 CSV 행, 코드, 고시일), 예상 결과, 실제 화면 결과를 검증 기록으로 보관.

원천 CSV와 스냅샷을 Git에 올릴지, Git LFS/내부 공유 저장소에 둘지는 팀과 합의하기. 원본 데이터는 공공데이터 포털 이용조건을 확인해야 함.

## 공식 API 병용금기 복합 규칙 (개발 브랜치)

현재 API 기반 검사 경로는 단일 규칙과 복합 규칙을 별도로 평가합니다.
복합 규칙의 각 구성성분은 같은 약품 안에서 확인해야 하며, 반대편 구성성분은 다른 선택 약품에서 확인해야 합니다. 같은 구성성분 그룹의 여러 M 원료코드는 대체 식별자로 취급합니다.

복합 규칙은 아래 조건을 모두 만족할 때만 자동 평가합니다.

- 원천의 단일/복합 유형이 명시되어 있음
- 복합 유형인 쪽은 `MIX` 또는 `MIXTURE_MIX`에서 추가 DUR 성분코드를 확인할 수 있음
- 그쪽에 기재된 모든 M 원료코드가 요구 구성성분에 모호하지 않게 매핑됨
- 요구 구성성분 각각을 서로 다른 M 원료코드로 구분할 수 있음

조건 중 하나라도 불명확하면 그 규칙은 `미확인`으로 남고, 전체 검사도 완료로 표시하지 않습니다. 현재 `dur_mapping.json`의 M→D 매핑은 단일 규칙에서 만들어져 복합 규칙 일부를 설명하지 못할 수 있습니다. 복합 유형/구성 필드를 새로 저장하려면 다음 과정을 다시 실행합니다.

```powershell
python scripts/fetch_dur_api.py
python -c "from app.services.dur_mapping import main; main()"
python -m unittest discover -s tests -p 'test_dur*.py' -v
```

이 구현은 복합 규칙의 구조적 매칭까지 지원하는 단계이며, DUR 원천 매핑 전체가 확인되었다는 의미는 아닙니다. `mapping_complete=false`, 누락된 성분코드 및 미해결 복합 규칙이 남아 있으면 화면의 검사 완료는 `아니요`로 유지합니다. 실제 데이터 전체에 대한 수집·변환·회귀 테스트가 끝나기 전에는 운영상 완전 검사로 취급하지 않습니다.

## 복합 규칙 구성성분별 원료코드 분리

복합 규칙의 `ORI`/`MIXTURE_ORI`에는 기본 DUR 성분 외에 추가 구성성분의 원료 식별자가 함께 있을 수 있습니다. 전체 ORI 코드를 `INGR_CODE` 하나에 연결하지 않습니다.

변환기는 ORI의 `[M...]`, `[A...]`, `[I...]` 식별자와 원료명을 분리하고, `MIX`/`MIXTURE_MIX`에 기록된 추가 D 성분코드·성분명과 비교합니다. 공백·구두점만 정규화한 구성성분명 포함 관계가 유일하게 성립하는 경우에만 해당 D 성분 그룹에 배정합니다.

- 같은 D 구성성분에 배정된 여러 M 코드는 대체 원료코드(OR)로 취급합니다.
- 서로 다른 D 구성성분은 한 품목 안에서 모두 확인되어야 합니다(AND).
- A/I 식별자는 원본 보존 및 감사용으로 남기지만, 제품 주성분 API와 정확히 대조할 수 있는 M 코드가 없는 구성성분은 미완료로 남깁니다.
- 이름 불일치, 동률 매칭, 코드 누락, M 코드가 없는 구성성분은 추정으로 배정하지 않습니다.
- ORI 또는 MIX의 코드 뒤에 명칭이 없거나 공백뿐이면 코드를 버리지 않고 해당 규칙을 미확인으로 남깁니다.
- 한쪽에 A/I 식별자만 있어 M 코드 목록이 비어 있는 복합 규칙도 로딩합니다. 해당 규칙만 미확인으로 집계하고, 나머지 판정 가능한 단일·복합 규칙은 계속 검사합니다.
- DUR 성분코드나 복합 구성성분 식별자가 없어 제외된 원천 행이 남으면 `mapping_complete=true`여도 전체 검사를 완료로 표시하지 않습니다.

따라서 변환기 변경 후에는 원본 API를 다시 받을 필요 없이, 이미 수집한 최신 `data/dur/dur_api_raw.json`에서 매핑 파일을 다시 만들 수 있습니다.

```powershell
python -c "from app.services.dur_mapping import main; main()"
python -m unittest discover -s tests -p "test_dur*.py" -v
```

새로 생성한 `dur_mapping.json`을 실제 검사에 사용하려면 위 변환을 반드시 실행해야 합니다. 이전 형식의 매핑 파일에는 구성성분별 `left_components`/`right_components`가 없으므로 복합 규칙은 미확인으로 처리됩니다.
