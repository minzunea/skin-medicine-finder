# 피부약 찾으세요 · 웹 틀

팀 기능 연결의 기준과 병목 공유 방법은 [docs/integration.md](docs/integration.md)를 먼저 확인하세요. 확정 기준은 `main`의 문서와 구현이며, 진행·지원 요청은 Basecamp에 관련 이슈·PR 링크로 남깁니다.

사진 중심 사용자 흐름의 설계 초안은 [사용자 흐름](docs/ux-flows.md)과 [화면 시안](docs/prototype/index.html)에서 확인할 수 있습니다.


FastAPI 한 앱이 Jinja2로 HTML을 렌더링하고 CSS도 제공합니다. 별도 프론트 서버나 프론트 빌드 과정이 없습니다.

약 검색(`/`), 약 상세조회(`/drug/{품목기준코드}`), 사진 분류(`/photo`), 약 비교(`/compare`, 동일성분 중복·병용금기)를 제공합니다. 검색·상세조회는 e약은요 API를, 약 비교는 선택된 2~5개 품목의 허가 상세·주성분 API를 실시간 조회하고 병용금기는 `data/dur/dur_mapping.json`(식약처 DUR 성분정보 API에서 만든 매핑)으로 확인합니다. 전체 품목 DB나 캐시 DB는 사용하지 않으며 API 키가 없으면 같은 품목코드의 고정 샘플로 실행됩니다.

## 실행

GitHub 초대를 수락한 뒤 저장소를 복제합니다.

```bash
git clone https://github.com/sangjaepark0000/skin-medicine-finder.git
```

Python 3.10 이상에서 저장소 루트 폴더를 기준으로 실행합니다. 이전 ZIP 시작본의 폴더 이름은 `web`이므로 ZIP을 쓰면 아래 `cd skin-medicine-finder` 대신 `cd web`을 사용합니다.

```bash
cd skin-medicine-finder
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock.txt
python -m uvicorn app.main:app --reload
```

브라우저에서 http://127.0.0.1:8000 으로 접속합니다.

Windows PowerShell에서는 가상환경 활성화 대신 직접 Python을 실행할 수 있습니다.

```powershell
cd skin-medicine-finder
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

`requirements.txt`는 기본 의존성 범위, `requirements.lock.txt`는 현재 실행 확인한 환경의 고정 버전 목록입니다. Python 3.14.7에서 화면 렌더링을 확인했습니다. 다른 Python 버전에서의 실행과 모델 라이브러리 호환성은 별도로 확인해야 합니다.

<a id="api-key-setup"></a>

## API 키 설정

| 실행 목적 | API 키 |
|---|---|
| 샘플 화면·기본 테스트 | 불필요 |
| 선택 품목의 실제 검색·상세·동일성분 조회 | 필요 |
| 공공 API 원본 수집·검증 | 필요 |

실제 검색·상세·동일성분 조회가 필요한 사람은 공공데이터포털에서 **의약품개요정보(e약은요)**와 **의약품 제품 허가정보**를 활용신청하고 발급받은 본인 키를 설정합니다. 팀원 모두가 화면을 보기 위해 키를 발급받을 필요는 없습니다. 키 값을 공유하는 대신 이 설정 방법을 공유합니다.

1. 저장소 루트에 `.env`가 **없을 때만** `.env.example`을 복사합니다. 기존 `.env`는 덮어쓰지 않습니다.

   ```bash
   if [ ! -f .env ]; then cp .env.example .env; fi
   chmod 600 .env
   ```

   Windows PowerShell:

   ```powershell
   if (!(Test-Path .env)) { Copy-Item .env.example .env }
   ```

2. 편집기로 `.env`의 `MFDS_API_KEY`에 발급받은 일반 인증키(Decoding)를 넣습니다. Encoding 키를 넣어도 앱에서 처리합니다. 다음은 실제 값이 아닌 자리표시자이며 주성분 endpoint는 08 주소를 유지합니다.

   ```dotenv
   MFDS_API_KEY=발급받은_인증키
   MFDS_INGREDIENT_ENDPOINT=https://apis.data.go.kr/1471000/DrugPrdtPrmsnInfoService08/getDrugPrdtMcpnDtlInq08
   ```

3. 앱과 수집 스크립트가 `.env`를 자동으로 읽습니다. 기존 환경변수가 우선하므로 값이 반영되지 않으면 같은 이름의 환경변수 설정을 확인합니다. 앱 설정을 바꿨으면 서버를 종료하고 다시 실행합니다.
4. 아래 명령으로 제한한 표본의 허가 상세·주성분을 수집하고 서로 대조할 수 있습니다. 앱은 이 파일을 런타임 DB로 사용하지 않습니다.

   ```bash
   python scripts/sync_ingredient_subset.py --term 타이레놀 --term 판콜 --limit 10
   ```

`.env`와 수집 원본은 Git에서 제외됩니다. 키는 코드·PR·Basecamp·채팅·스크린샷에 넣지 않습니다. 공유할 때는 설정 완료 여부와 오류의 키 없는 요약만 남깁니다.

## 파일 구조

```text
skin-medicine-finder/
├── README.md
├── requirements.txt
├── requirements.lock.txt
└── app/
    ├── __init__.py
    ├── main.py
    ├── views.py
    ├── config.py
    ├── schemas.py
    ├── features/
    │   ├── __init__.py
    │   ├── search.py
    │   ├── search_sample.py
    │   ├── photo.py
    │   └── compare.py
    ├── services/
    │   ├── __init__.py
    │   └── selection.py
    ├── templates/
    │   ├── base.html
    │   ├── search.html
    │   ├── drug_detail.html
    │   ├── photo.html
    │   ├── compare.html
    │   └── compare/
    │       ├── duplicate_result.html
    │       └── dur_result.html
    └── static/
        └── style.css
```

## 화면과 서버를 함께 개발하는 방식

브라우저가 FastAPI 경로에 요청하면 Python에서 데이터를 처리하고 Jinja2 템플릿에 전달해 완성된 HTML을 반환합니다. 공통 레이아웃은 `base.html`에 있고 CSS도 같은 서버에서 제공합니다. 기능별로 입력부터 결과 화면까지 함께 구현하는 방식입니다. 역할은 조율·리뷰 연락처이며 필요한 기능은 누구나 먼저 구현하고 PR로 공유할 수 있습니다.

별도 프론트 프로젝트·개발 서버·빌드·배포와 화면/서버 간 JSON 연동 부담을 줄이기 위해 이 구조를 사용합니다. 기존 계획의 Python/FastAPI는 유지하며, 서버가 화면까지 렌더링하도록 공통 틀을 마련했습니다. 별도 프론트 프레임워크는 도입하지 않았습니다.

## 수정 위치

- `app/main.py`: 서버 설정과 기능 라우터 등록
- `app/views.py`: 공통 템플릿 설정
- `app/templates/base.html`: 공통 헤더·메뉴·푸터
- `app/static/style.css`: 공통 스타일과 모바일 레이아웃

| 기능 | Python 파일 (`app/features/`) | 화면 (`app/templates/`) |
|---|---|---|
| 약 검색·상세조회 | `search.py`, `search_sample.py` | `search.html`, `drug_detail.html` |
| 사진 분류 | `photo.py` | `photo.html` |
| 약 비교 (동일성분 중복·병용금기) | `compare.py` | `compare.html`, `compare/duplicate_result.html`, `compare/dur_result.html` |

담당자는 자기 Python 파일에 요청 처리와 로직을, 대응하는 템플릿에 화면을 추가합니다. 새 요청 경로도 자기 파일의 `router`에 등록하면 되므로 `main.py`를 수정할 필요가 없습니다. 검색과 상세조회는 각각 `/`와 `/drug/{item_seq}`에서 처리합니다.

비교 화면(`/compare`)에서 **검사하기**를 누르면 `POST /compare/check`가 성분을 한 번 조회해 동일성분 결과(`compare/duplicate_result.html`)와 병용금기 결과(`compare/dur_result.html`)를 함께 돌려줍니다.

`main.py`, `views.py`, `base.html`, `style.css`, 비교 화면 조립과 선택 영역은 공통 파일입니다. 수정 전 팀원과 조율합니다. 검색·비교·동일성분 화면은 GET 쿼리의 반복 `item_seq`로 선택 목록을 공유합니다. 독립 비교 화면에서도 선택을 바꿀 수 있습니다. 검색·동일성분은 런타임 DB 없이 각 공식 API를 조회하고, 블록마다 요청·결과·오류를 독립 처리합니다.

기능을 추가할 때 Python 로직의 결과를 템플릿에 전달하면 됩니다. 부분 갱신이 필요해질 때만 JavaScript 등을 추가합니다.

## 기능 개발 순서

1. 실행 후 자기 기능 화면이 열리는지 확인합니다.
2. 자기 템플릿에 입력 폼과 결과 영역을 만듭니다. 준비가 된 입력과 버튼의 `disabled`를 제거하고 폼의 `action`과 `method`를 자기 처리 경로에 연결합니다.
3. 자기 Python 파일의 `router`에 GET/POST 경로를 추가합니다. 화면 안에 폼을 두고 같은 FastAPI 앱으로 요청합니다.
4. 샘플 데이터로 화면과 로직을 먼저 연결합니다. 이후 담당 공공 API·모델을 연결하고 정상/빈 결과/오류를 확인합니다. 기능 자체의 원천 자료 저장이 필요하면 별도로 근거와 갱신 방식을 정합니다. 파일·폼 처리를 추가하면 `python-multipart` 등 필요한 의존성도 기록합니다.
5. `templates.TemplateResponse(request=request, name="…html", context={"결과변수": 결과})`로 데이터를 넘기고 템플릿에서 표시합니다. 비교 기능은 두 블록을 각각 별도 요청·결과 영역으로 처리하도록 구현합니다. 처음에는 별도 결과 페이지를 추가해도 됩니다.
6. 실행 방법, 새 의존성, 입력·결과와 확인 기록을 담당 작업에 남깁니다. 의존성을 추가하면 `requirements.txt`와 고정 버전 목록을 함께 갱신합니다.

선택 목록 형식은 공통 계약을 따르되 다른 기능의 구현을 기다릴 필요 없이 자기 기능은 샘플 입력으로 시작할 수 있습니다. 선택 목록은 검색·비교 화면 사이의 링크와 폼에 전달됩니다. 전역 저장소나 사용자 계정에는 저장하지 않으며, 사진 분류 화면으로 전환하거나 새로 `/`에 접속하면 전달하지 않습니다. API 키, 수집 원본, 모델 파일은 공유 코드에 넣지 않습니다.

GitHub 저장소: https://github.com/sangjaepark0000/skin-medicine-finder

ZIP은 최초 시작본입니다. 이후 수정은 저장소를 기준으로 기능별 브랜치와 PR로 합칩니다.

```bash
git switch -c feature/duplicates
# 자기 기능 파일을 수정하고 실행 확인
git add app/features/compare.py app/templates/compare/duplicate_result.html
git commit -m "Implement ingredient duplicate check"
git push -u origin feature/duplicates
```

위 예시는 동일성분 기능입니다. 구현할 기능 이름과 파일로 바꾸고 GitHub에서 `main` 대상 PR을 만듭니다.

## 서버 실행

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

위 명령은 단일 웹 프로세스를 실행합니다. 실제 외부 배포의 HTTPS와 프로세스 관리는 배포 환경에서 설정합니다.

## 브라우저 E2E 테스트 (tester-army/e2e)

Node.js 24.8 이상(또는 22.22.3 이상인 Node.js 22)과 위 Python 실행 환경을 준비한 뒤 실행합니다.

```bash
npm ci
npm run test:e2e
```

러너가 FastAPI를 빈 포트에서 시작하고 Chromium으로 메뉴 이동을 확인한 뒤 서버를 종료합니다. 첫 실행에서는 브라우저를 다운로드합니다. 테스트는 `tests/navigation.e2e.ts`, 설정은 `e2e.config.ts`, 결과와 trace는 `.e2e/`에 있습니다. 기본 E2E는 `MFDS_API_KEY`를 비워 고정 샘플을 사용합니다. Python 경로는 기본 `.venv/bin/python`이며 Windows/다른 환경에서는 `E2E_PYTHON` 환경변수로 변경합니다. npm 스크립트의 환경변수 표기는 Bash/WSL 기준입니다.

현재 테스트는 메뉴 이동, 검색→선택→동일성분 비교와 선택 수정, 복합제 중복 결과, 중복 없음, 성분 미확인, 선택 개수 오류와 알 수 없는 품목을 검사합니다. 모델/API 키 없이 실행하며 자연어 `agent.act`는 아직 연결하지 않았습니다. npm 의존성은 테스트용이며 웹서비스 실행에는 필요하지 않습니다.

## 동일성분 중복 확인

검색 결과에서 약 2~5개를 선택한 뒤 `/compare`에서 **검사하기**를 누릅니다. API 키가 없으면 검색과 동일성분 기능이 함께 사용하는 타이레놀·판콜에이·후시딘·어린이타이레놀 품목코드로 화면과 로직을 확인합니다. 표본은 실제 서비스 조회를 대신하지 않습니다.

- 비교 로직: `app/services/duplicates.py`
- 실시간 자료 조회·검증: `app/services/ingredient_data.py`
- 결과 화면: `app/templates/compare/duplicate_result.html`

성분명 대신 원료코드로 비교하고 복합제의 모든 확인된 유효성분을 검사합니다. 같은 약이나 성분이 반복되어도 자기 자신과 중복으로 세지 않습니다. 미확인·부분 확인 약이 있으면 알려진 중복은 표시하되 검사 완료로 처리하지 않습니다. 알 수 없는 품목도 성분 미확인으로 표시합니다. 염·수화물 등 코드가 다른 성분을 임의로 합치지 않습니다.

실제 비교는 선택된 각 `item_seq`로 허가 상세와 주성분 API를 조회합니다. 허가 상세의 `MATERIAL_NAME` 성분명 집합과 주성분의 `MTRAL_NM`을 공백·대소문자만 정규화해 대조하고, 확인된 원료코드만 비교합니다. API 실패, 품목 없음, 응답 불완전은 서로 다른 상태로 기록하며 어느 경우도 “중복 없음”으로 바꾸지 않습니다.

```bash
.venv/bin/python -m unittest discover -s tests -p 'test_*.py'
npm run test:e2e
```

공통 DB나 캐시 DB는 현재 사용하지 않습니다. API 호출량·반복 조회·지연·장애가 실제 문제로 측정되거나, 전체 품목 성분 검색·결과 재현·사용자 이력 같은 영속 요구가 생길 때 다시 검토합니다. DUR 규칙·식별자 매핑처럼 기능 자체의 원천 자료 저장은 별도 판단입니다.

## 병용금기 자료 다시 만들기

병용금기는 `data/dur/dur_mapping.json`(식약처 DUR 성분정보 병용금기 API에서 만든 매핑)으로 검사합니다. 단일 규칙과 복합 규칙을 따로 평가하고, 판정할 수 없는 규칙이 남으면 검사 완료로 표시하지 않습니다. 복합 규칙 판정 조건과 자료 범위는 [docs/DUR_SETUP.md](docs/DUR_SETUP.md)를 참고하세요. 자료를 다시 만들 때는 아래 순서로 실행합니다.

```powershell
python scripts/fetch_dur_api.py
python -c "from app.services.dur_mapping import main; main()"
python -m unittest discover -s tests -p 'test_dur*.py' -v
```

## 08 API 실제 데이터 검증 (2026-10-07)

서비스 주소는 `https://apis.data.go.kr/1471000/DrugPrdtPrmsnInfoService08`입니다. `getDrugPrdtPrmsnDtlInq08`의 `item_name`으로 허가 상세를 검색하고, 정상·일반의약품·수출 전용 제외 조건에 맞는 품목을 선택합니다. 주성분은 `getDrugPrdtMcpnDtlInq08`에 **대소문자가 구분되는 `Item_seq`**를 전달해 정확 조회합니다. 기존 07 주소 호출은 인증 오류가 났고 08 주소에서는 정상 응답을 확인했습니다. 근거: [공식 API 안내](https://www.data.go.kr/data/15095677/openapi.do)와 로컬 원본 `data/raw/subset08/`.

```bash
.venv/bin/python scripts/sync_ingredient_subset.py --term 타이레놀 --term 판콜 --limit 10
.venv/bin/python scripts/collect_ingredients.py --item-seq 202106092 --rows 100 --max-pages 1
```

`sync_ingredient_subset.py`는 제한한 일부 품목만 수집합니다. 각 품목의 주성분 페이지 수집 완료, 응답 품목코드 일치, 원료코드·원료명 누락을 확인하고 허가 상세의 `MATERIAL_NAME` 성분명 목록과 주성분의 `MTRAL_NM`을 공백·대소문자만 정규화해 대조합니다. 대조되지 않은 원료는 비교 자료에 포함하지 않고 해당 약을 미확인으로 남깁니다. 성분명을 임의로 동의어로 바꾸거나 염·수화물·과립의 다른 코드를 합치지 않습니다. 동일 원료가 층별·내수/수출별로 반복되면 원료코드는 한 번만 비교합니다. 검증 기록은 `data/raw/subset08/normalized/verification.json`에 저장합니다.

타이레놀 7개와 판콜 3개, 합계 10개 일반의약품·26개 품목별 원료코드 표본을 대조했고 10개 모두 허가 상세의 성분명 집합과 주성분 응답이 일치했습니다. 이 원본과 CSV는 검증 기록일 뿐 앱의 런타임 저장소가 아닙니다. 전체 주성분 API의 탐색 응답은 125,678행이지만 전체 수집하지 않았습니다.

## 의약품안전나라 표본 대조 결과 (2026-10-07)

[검증 기록](docs/ingredient-verification.json)에 품목별 공식 상세 URL, 조회 시각, 원본 HTML SHA-256, 비교 항목별 결과, 성분 표와 API 분량을 기록했습니다. API와 별도로 공개 상세 HTML의 기본정보·유효성분 표를 읽었습니다. 화면에 표시되는 성분명·분량·단위를 사용하고, 원료코드는 동일 표 행에 포함된 페이지 데이터에서 확인해 보이는 성분명과 일치하는지도 검사했습니다. 첨가제 목록은 유효성분 표에 포함하지 않습니다. 두 채널 모두 식약처 자료이므로 다른 기관의 독립 원천 검증은 아닙니다.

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

검증 스크립트는 저장한 API 원본과 공개 상세 HTML을 다시 대조합니다. 현재 통합 기준으로 Python 단위 테스트 43개와 Chromium E2E 5개가 통과합니다.
