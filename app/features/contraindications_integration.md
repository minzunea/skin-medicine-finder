# 병용금기 슬라이스 연결 가이드

## 포함된 파일

- `app/features/contraindications.py` : `POST /compare/contraindications` 에서 반복 `item_seq` 폼 입력(2~5개), 성분 집합 비교, 독립 HTML fragment 반환
- `app/templates/compare/contraindications.html` : 비동기 결과 영역 전용 템플릿
- `app/services/dur_data.py` : 검증한 JSON 스냅샷 로더 (신규 파일)

## 연결 전제

- `app.schemas`: `MIN_COMPARE_ITEMS`, `MAX_SELECTED_ITEMS` 필요
- `app.services.selection`: `selected_items`, `selection_url` 필요
- `app.views`: `templates` 필요
- `main.py`에 기존 contraindications router 등록 유지
- 비교 페이지는 `item_seq`마다 `<input type="hidden" name="item_seq" value="...">` 생성. JS는 이 폼을 fetch POST하고 *병용금기 결과 컨테이너에만* HTML을 넣어야 함. 기존 `drug1/drug2` 입력 UI는 교체 대상.
- 화면의 동일성분 결과 DOM은 DUR 요청 실패와 독립적으로 유지. 목록 변경 시 DUR 결과를 삭제하거나 '재검사 필요' 상태로 바꿀 것.
- 단일 `/compare` 전체 화면 템플릿은 업로드되지 않아 이번 산출물에는 미포함.

## 실제 자료원 후보와 주의

공식 식약처 *의약품안전사용서비스(DUR)품목정보*의 병용금기 데이터와 *의약품 제품 허가정보*의 주성분 목록이 후보. API의 정확한 출력 열, 원천의 성분코드 종류, 품목코드 연결 가능 여부 및 전량 수집 방식은 명세/표본 확인 후 확정해야 한다. e약은요 상세의 상호작용 **서술문**은 DUR 구조화 규칙이 아니므로 이를 자동으로 금기 관계로 해석하지 않는다.

## 현재 자료 방식

`DUR_SNAPSHOT_PATH` 환경변수를 검증 후 변환한 **로컬 JSON 파일 절대경로**로 지정. 제공된 파일이 없거나 설정이 없으면 검사 미완료를 표시한다. Git에 실제 원천자료·키를 커밋하지 않는다. 단, 이 파일을 로딩했다고 원천 검증을 완료한 것은 아니다.

```json
{
  "source": "정확한 공식 원천명/버전",
  "as_of": "YYYY-MM-DD",
  "mapping_complete": false,
  "covered_codes": [],
  "products": {
    "품목기준코드": {
      "name": "약품명",
      "ingredients": [
        {"code": "공통-성분코드", "name": "성분명", "amount": null, "unit": null, "basis": null}
      ]
    }
  },
  "rules": [
    {"left_code": "성분코드1", "right_code": "성분코드2", "reason": "원문 사유", "conditions": "원문 조건", "source": "출처", "as_of": "YYYY-MM-DD"}
  ]
}
```

- `covered_codes`: **해당 성분의 DUR 금기 관계를 빠짐없이 수집하고 정상 조회한 코드**만 기입해야 함. 규칙 하나를 찾았다는 이유만으로 기록하면 안 됨.
- `mapping_complete`: 성분 식별자 체계의 전반적인 연결/수집 범위를 검증했을 때만 `true`. 일부 품목에 대해 확인이 끝나도 전체 관계가 불완전하면 false.
- `amount: null`: 확인 불가. 임의로 0으로 기록하지 말 것. `unit`은 mg 등, `basis`는 1정당 같은 기준 단위.
- 이 JSON 계약은 **앱 내부 변환 포맷**이며 공식 API 응답 형식이 아님.
- DUR 조회/적재 배치, 원천 열 명세와 매핑 검증 기록은 아직 구현/확인하지 못했음. 따라서 현 상태로는 **실제 DUR 검사 완료라고 표시할 수 없음.**

## 테스트

`python -m unittest discover -s tests` (프로젝트에 동봉된 테스트와 아래 예제 통합 시). 실제 표본 검증에는 공식 DUR 출처/기준일/정확한 성분코드를 확정해 테스트 데이터를 교체해야 함.
