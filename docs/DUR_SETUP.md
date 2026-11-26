# DUR 병용금기 자료와 검사

병용금기는 식약처 **DUR 성분정보 병용금기 OpenAPI**에서 만든 매핑 파일로 검사합니다. 예전 CSV 스냅샷 방식(`build_dur_snapshot.py`, `dur_snapshot.json`, `/compare/contraindications` 단독 페이지)은 삭제되었습니다.

## 구성
- `scripts/fetch_dur_api.py`: API 전체 자료를 받아 `data/dur/dur_api_raw.json`으로 저장 (`.env`의 `MFDS_API_KEY` 필요)
- `app/services/dur_mapping.py`: 원천 자료를 `data/dur/dur_mapping.json`(M 원료코드 ↔ DUR 성분코드, 단일·복합 규칙)으로 변환
- `app/services/dur_api_check.py`: 선택한 약의 주성분 원료코드와 매핑을 대조해 단일·복합 규칙을 판정
- 화면: `/compare`에서 **검사하기** → `POST /compare/check` → `app/templates/compare/dur_result.html`
- 테스트: `tests/test_dur_api_check.py`, `tests/test_dur_mapping.py`

원천 자료(`data/dur/dur_api_raw.json`)도 팀 합의에 따라 Git에 함께 올립니다. 그래서 변환기만 바꾼 경우에는 API를 다시 받지 않고 매핑을 다시 만들 수 있습니다. `data/`는 `.gitignore`에 들어 있으므로 두 파일을 갱신할 때는 `git add -f data/dur/dur_api_raw.json data/dur/dur_mapping.json`으로 추가합니다. 원본 데이터는 공공데이터 포털 이용조건을 따릅니다.

## 확인 예시 (복용 안내가 아님)
`http://127.0.0.1:8000/compare?item_seq=199201802&item_seq=199300273`에서 **검사하기**를 누르면 케토코나졸(코모졸크림)과 돔페리돈(멕시롱액)의 병용금기 관계가 표시됩니다. 매핑되지 않은 규칙이 남아 있어 검사 완료는 `아니요`로 표시되는 것이 정상입니다.

## 남은 작업
1. 품목별 성분 함량·단위·기준 단위 확보 (지금은 용량 조건을 판정하지 않음).
2. 원료코드 매핑이 없어 제외되는 DUR 규칙 처리.
3. DUR 원천의 수록 범위와 기준일 확인.
4. 품목·제형·용량/시간 조건이 필요한 관계는 확정 여부를 별도로 표현.
5. 공식 근거(원천 행, 코드, 고시일), 예상 결과, 실제 화면 결과를 검증 기록으로 보관.

## 공식 API 병용금기 복합 규칙

현재 API 기반 검사 경로는 단일 규칙과 복합 규칙을 별도로 평가합니다.
복합 규칙의 각 구성성분은 같은 약품 안에서 확인해야 하며, 반대편 구성성분은 다른 선택 약품에서 확인해야 합니다. 같은 구성성분 그룹의 여러 M 원료코드는 대체 식별자로 취급합니다.

복합 규칙은 아래 조건을 모두 만족할 때만 자동 평가합니다.

- 원천의 단일/복합 유형이 명시되어 있음
- 복합 유형인 쪽은 `MIX` 또는 `MIXTURE_MIX`에서 추가 DUR 성분코드를 확인할 수 있음
- 그쪽에 기재된 모든 M 원료코드가 요구 구성성분에 모호하지 않게 매핑됨
- 요구 구성성분 각각을 서로 다른 M 원료코드로 구분할 수 있음

조건 중 하나라도 불명확하면 그 규칙은 `미확인`으로 남고, 전체 검사도 완료로 표시하지 않습니다. 현재 `dur_mapping.json`의 M→D 매핑은 단일 규칙에서 만들어져 복합 규칙 일부를 설명하지 못할 수 있습니다. 복합 유형/구성 필드를 새로 저장하려면 다음 과정을 다시 실행합니다.

```powershell
python -m scripts.fetch_dur_api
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

따라서 변환기 변경 후에는 원본 API를 다시 받을 필요 없이, 저장소에 포함된 `data/dur/dur_api_raw.json`에서 매핑 파일을 다시 만들 수 있습니다. 원천 자료 자체를 새로 받을 때만 `python -m scripts.fetch_dur_api`를 실행합니다(저장소 루트에서 `-m`으로 실행해야 `app` 모듈을 찾습니다).

```powershell
python -c "from app.services.dur_mapping import main; main()"
python -m unittest discover -s tests -p "test_dur*.py" -v
```

새로 생성한 `dur_mapping.json`을 실제 검사에 사용하려면 위 변환을 반드시 실행해야 합니다. 이전 형식의 매핑 파일에는 구성성분별 `left_components`/`right_components`가 없으므로 복합 규칙은 미확인으로 처리됩니다.

> 현재 저장소의 `data/dur/dur_mapping.json`은 2026-11-26에 API 원천 1,836건으로 다시 만든 새 형식입니다. 복합 규칙 706건 중 458건은 판정 가능, 248건은 구성성분 매핑이 불충분해 미확인입니다(이전 형식에서는 632건 모두 미확인). DUR API를 쓰려면 공공데이터포털에서 "의약품안전사용서비스(DUR)성분정보" 활용신청이 필요합니다.
