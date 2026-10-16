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
