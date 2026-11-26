# 성분 자료 검증 기록

동일성분 비교에 쓰는 허가 상세·주성분 API 자료를 실제 데이터와 대조한 기록입니다. 앱은 이 원본을 런타임 저장소로 쓰지 않습니다.

## 08 API 실제 데이터 검증 (2026-10-07)

서비스 주소는 `https://apis.data.go.kr/1471000/DrugPrdtPrmsnInfoService08`입니다. `getDrugPrdtPrmsnDtlInq08`의 `item_name`으로 허가 상세를 검색하고, 정상·일반의약품·수출 전용 제외 조건에 맞는 품목을 선택합니다. 주성분은 `getDrugPrdtMcpnDtlInq08`에 **대소문자가 구분되는 `Item_seq`**를 전달해 정확 조회합니다. 기존 07 주소 호출은 인증 오류가 났고 08 주소에서는 정상 응답을 확인했습니다. 근거: [공식 API 안내](https://www.data.go.kr/data/15095677/openapi.do)와 로컬 원본 `data/raw/subset08/`.

```bash
.venv/bin/python scripts/sync_ingredient_subset.py --term 타이레놀 --term 판콜 --limit 10
.venv/bin/python scripts/collect_ingredients.py --item-seq 202106092 --rows 100 --max-pages 1
```

`sync_ingredient_subset.py`는 제한한 일부 품목만 수집합니다. 각 품목의 주성분 페이지 수집 완료, 응답 품목코드 일치, 원료코드·원료명 누락을 확인하고 허가 상세의 `MATERIAL_NAME` 성분명 목록과 주성분의 `MTRAL_NM`을 공백·대소문자만 정규화해 대조합니다. 대조되지 않은 원료는 비교 자료에 포함하지 않고 해당 약을 미확인으로 남깁니다. 성분명을 임의로 동의어로 바꾸거나 염·수화물·과립의 다른 코드를 합치지 않습니다. 동일 원료가 층별·내수/수출별로 반복되면 원료코드는 한 번만 비교합니다. 검증 기록은 `data/raw/subset08/normalized/verification.json`에 저장합니다.

타이레놀 7개와 판콜 3개, 합계 10개 일반의약품·26개 품목별 원료코드 표본을 대조했고 10개 모두 허가 상세의 성분명 집합과 주성분 응답이 일치했습니다. 이 원본과 CSV는 검증 기록일 뿐 앱의 런타임 저장소가 아닙니다. 전체 주성분 API의 탐색 응답은 125,678행이지만 전체 수집하지 않았습니다.

## 의약품안전나라 표본 대조 결과 (2026-10-07)

[검증 기록](ingredient-verification.json)에 품목별 공식 상세 URL, 조회 시각, 원본 HTML SHA-256, 비교 항목별 결과, 성분 표와 API 분량을 기록했습니다. API와 별도로 공개 상세 HTML의 기본정보·유효성분 표를 읽었습니다. 화면에 표시되는 성분명·분량·단위를 사용하고, 원료코드는 동일 표 행에 포함된 페이지 데이터에서 확인해 보이는 성분명과 일치하는지도 검사했습니다. 첨가제 목록은 유효성분 표에 포함하지 않습니다. 두 채널 모두 식약처 자료이므로 다른 기관의 독립 원천 검증은 아닙니다.

**10/10품목의 품목코드·제품명·일반의약품 여부·유효성분명·원료코드·성분 행 단위가 일치했습니다.** 함량은 별도 대조 항목입니다. 6품목은 분량 행까지 일치했고 4품목은 API `QNT` 누락 또는 층별 분량 표현 차이로 미검증입니다. 함량 4품목을 일치나 확정 오류로 처리하지 않습니다. 현재 기능은 원료코드 중복만 검사하며 함량을 저장·표시·합산하지 않습니다.

| 품목코드·공식 상세 | 제품명 | 성분 식별 대조 | 함량 대조 |
|---|---|---|---|
| [202005623](https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq=202005623) | 어린이타이레놀산160밀리그램(아세트아미노펜) | 일치 | 일치 |
| [202106092](https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq=202106092) | 타이레놀정500밀리그람(아세트아미노펜) | 일치 | 일치 |
| [202106954](https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq=202106954) | 타이레놀콜드-에스정 | 일치 | 미검증 |
| [202200407](https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq=202200407) | 타이레놀8시간이알서방정(아세트아미노펜) | 일치 | 미검증 |
| [202200525](https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq=202200525) | 어린이타이레놀현탁액(아세트아미노펜) | 일치 | 일치 |
| [202200658](https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq=202200658) | 우먼스타이레놀정 | 일치 | 일치 |
| [202201300](https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq=202201300) | 타이레놀산500밀리그램(아세트아미노펜) | 일치 | 미검증 |
| [196800036](https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq=196800036) | 판콜에이내복액 | 일치 | 일치 |
| [198900672](https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq=198900672) | 판콜에스내복액 | 일치 | 일치 |
| [201802134](https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq=201802134) | 판콜아이콜드시럽 | 일치 | 미검증 |

재검증은 아래 명령으로 수행합니다. 공개 페이지를 조회할 수 없거나 필수 표를 찾지 못하면 `unverified`, 식별정보·성분 집합이 다르면 `mismatch`로 남기고 종료 코드 1을 반환합니다. 함량 상태는 별도 보고하며 성분 식별의 통과 여부를 바꾸지 않습니다. `--from-saved-html`은 저장한 원본을 재분석하는 옵션이고 최신 웹 조회가 아닙니다.

```bash
.venv/bin/python scripts/verify_nedrug.py
.venv/bin/python scripts/verify_nedrug.py --from-saved-html
```

검증 스크립트는 저장한 API 원본과 공개 상세 HTML을 다시 대조합니다.
