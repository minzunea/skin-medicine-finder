# 피부약 찾으세요 · 웹 틀

팀 기능 연결의 기준과 병목 공유 방법은 [docs/integration.md](docs/integration.md)를 먼저 확인하세요. 이 브랜치의 규칙은 리뷰용 제안이며, 확정 기준은 리뷰·병합 후 `main`입니다. 진행·지원 요청은 Basecamp에 관련 이슈·PR 링크로 남깁니다.


FastAPI 한 앱이 Jinja2로 HTML을 렌더링하고 CSS도 제공합니다. 별도 프론트 서버나 프론트 빌드 과정이 없습니다.

약 검색(`/`), 사진 분류(`/photo`), 약 비교(`/compare`)의 공통 화면과 동일성분 비교(`/compare/duplicates`)를 제공합니다. 동일성분 비교는 담당 기능 전용 SQLite 자료를 읽으며 DB 경로가 없으면 가상 샘플로 실행합니다. 성분 DB의 약 이름 검색·선택과 비교 전달이 연결돼 있습니다. e약은요 증상 검색·상세조회, 사진 분류·병용금기는 아직 연결하지 않았습니다. 08 버전 주성분·허가 상세 API 인증 호출을 확인했고, 정상 일반의약품 10개를 수집·대조해 로컬 DB에 연결했습니다. DB 경로가 없으면 샘플 모드입니다.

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

| 실행 목적 | API 키 | DB 설정 |
|---|---|---|
| 샘플 화면·기본 테스트 | 불필요 | `INGREDIENT_DB_PATH`를 비움 |
| 이미 만들어진 실제 성분 DB 조회 | 불필요 | 로컬 DB 경로 지정 |
| 공공 API에서 실제 데이터 수집·갱신 | 필요 | 수집 후 DB 경로 지정 |

API 수집을 할 사람은 의약품 제품 허가정보 활용신청으로 발급받은 본인 키를 설정합니다. 팀원 모두가 화면을 보기 위해 키를 발급받을 필요는 없습니다. 키 값을 공유하는 대신 이 설정 방법을 공유합니다.

1. 저장소 루트에 `.env`가 **없을 때만** `.env.example`을 복사합니다. 기존 `.env`는 덮어쓰지 않습니다.

   ```bash
   if [ ! -f .env ]; then cp .env.example .env; fi
   chmod 600 .env
   ```

   Windows PowerShell:

   ```powershell
   if (!(Test-Path .env)) { Copy-Item .env.example .env }
   ```

2. 편집기로 `.env`의 `MFDS_API_KEY`에 발급받은 일반 인증키(Decoding)를 넣습니다. 다음은 실제 값이 아닌 자리표시자입니다. 주성분 endpoint는 08 주소를 유지합니다.

   ```dotenv
   MFDS_API_KEY=발급받은_인증키
   MFDS_INGREDIENT_ENDPOINT=https://apis.data.go.kr/1471000/DrugPrdtPrmsnInfoService08/getDrugPrdtMcpnDtlInq08
   INGREDIENT_DB_PATH=
   ```

3. 앱과 수집 스크립트가 `.env`를 자동으로 읽습니다. 기존 환경변수가 우선하므로 값이 반영되지 않으면 같은 이름의 환경변수 설정을 확인합니다. 앱 설정을 바꿨으면 서버를 종료하고 다시 실행합니다.
4. 아래 명령으로 표본을 수집·검증해 `data/ingredients.db`를 만들 수 있습니다. 수집 범위·원본 재사용·검증 방법은 아래 실제 데이터 연결 절을 참조합니다.

   ```bash
   python scripts/sync_ingredient_subset.py --term 타이레놀 --term 판콜 --limit 10
   ```

5. 실제 DB를 화면에서 보려면 `.env`를 `INGREDIENT_DB_PATH=data/ingredients.db`로 바꾸고 서버를 다시 실행합니다. 샘플로 돌아가려면 값을 비웁니다. 기존 DB 조회에는 API를 호출하지 않습니다.

`.env`·실제 DB·원본은 Git에서 제외됩니다. 키는 코드·PR·Basecamp·채팅·스크린샷에 넣지 않습니다. 공유할 때는 설정 완료 여부와 오류의 키 없는 요약만 남깁니다.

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
    ├── features/
    │   ├── __init__.py
    │   ├── search.py
    │   ├── photo.py
    │   ├── compare.py
    │   ├── contraindications.py
    │   └── duplicates.py
    ├── templates/
    │   ├── base.html
    │   ├── search.html
    │   ├── photo.html
    │   ├── compare.html
    │   └── compare/
    │       ├── selection.html
    │       ├── contraindications.html
    │       └── duplicates.html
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
| 약 검색·상세조회 개발 시작점 | `search.py` | `search.html` |
| 사진 분류 | `photo.py` | `photo.html` |
| 비교 화면 조립·공유 선택 영역 | `compare.py` | `compare.html`, `compare/selection.html` |
| 병용금기 | `contraindications.py` | `compare/contraindications.html` |
| 동일성분 중복 | `duplicates.py` | `compare/duplicates.html` |

담당자는 자기 Python 파일에 요청 처리와 로직을, 대응하는 템플릿에 화면을 추가합니다. 새 요청 경로도 자기 파일의 `router`에 등록하면 되므로 `main.py`를 수정할 필요가 없습니다. 약 상세조회 화면과 경로는 아직 없습니다. 검색 담당자가 해당 파일에서 추가하면 됩니다.

비교 화면은 선택 영역과 두 기능 템플릿을 include로 조립합니다. 병용금기와 동일성분은 별도 블록으로 구현합니다. 다른 기능의 블록도 필요하면 수정할 수 있으며 진행 중인 작업과 겹치면 먼저 범위를 알립니다. `/compare/contraindications`는 개발용 HTML 조각입니다. `/compare/duplicates`는 약 선택 폼과 결과를 포함한 독립 화면입니다. 비교 화면의 동일성분 블록에서 이 화면으로 이동할 수 있습니다.

`main.py`, `views.py`, `base.html`, `style.css`, 비교 화면 조립과 선택 영역은 공통 파일입니다. 수정 전 팀원과 조율합니다. 검색·비교·동일성분 화면은 GET 쿼리의 반복 `item_seq`로 선택 목록을 공유합니다. 독립 비교 화면에서도 선택을 바꿀 수 있습니다. 공통 DB와 e약은요 연결은 팀원 합의가 필요합니다. 현재는 블록마다 별도 입력·결과 처리를 개발할 수 있는 파일 경계만 마련했습니다.

기능을 추가할 때 Python 로직의 결과를 템플릿에 전달하면 됩니다. 부분 갱신이 필요해질 때만 JavaScript 등을 추가합니다.

## 기능 개발 순서

1. 실행 후 자기 기능 화면이 열리는지 확인합니다.
2. 자기 템플릿에 입력 폼과 결과 영역을 만듭니다. 준비가 된 입력과 버튼의 `disabled`를 제거하고 폼의 `action`과 `method`를 자기 처리 경로에 연결합니다.
3. 자기 Python 파일의 `router`에 GET/POST 경로를 추가합니다. 화면 안에 폼을 두고 같은 FastAPI 앱으로 요청합니다.
4. 샘플 데이터로 화면과 로직을 먼저 연결합니다. 이후 담당 공공 API·DB·모델을 연결하고 정상/빈 결과/오류를 확인합니다. 파일·폼 처리를 추가하면 `python-multipart` 등 필요한 의존성도 기록합니다.
5. `templates.TemplateResponse(request=request, name="…html", context={"결과변수": 결과})`로 데이터를 넘기고 템플릿에서 표시합니다. 비교 기능은 두 블록을 각각 별도 요청·결과 영역으로 처리하도록 구현합니다. 처음에는 별도 결과 페이지를 추가해도 됩니다.
6. 실행 방법, 새 의존성, 입력·결과와 확인 기록을 담당 작업에 남깁니다. 의존성을 추가하면 `requirements.txt`와 고정 버전 목록을 함께 갱신합니다.

공통 DB·선택 목록 형식은 협의가 필요하지만, 다른 기능의 구현을 기다릴 필요 없이 자기 기능은 샘플 입력으로 시작할 수 있습니다. 선택 목록은 검색·비교 화면 사이의 링크와 폼에 전달됩니다. 전역 저장소나 사용자 계정에는 저장하지 않으며, 사진 분류 화면으로 전환하거나 새로 `/`에 접속하면 전달하지 않습니다. API 키, DB, 데이터 원본, 모델 파일은 공유 코드에 넣지 않습니다.

GitHub 저장소: https://github.com/sangjaepark0000/skin-medicine-finder

ZIP은 최초 시작본입니다. 이후 수정은 저장소를 기준으로 기능별 브랜치와 PR로 합칩니다.

```bash
git switch -c feature/duplicates
# 자기 기능 파일을 수정하고 실행 확인
git add app/features/duplicates.py app/templates/compare/duplicates.html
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

러너가 FastAPI를 빈 포트에서 시작하고 Chromium으로 메뉴 이동을 확인한 뒤 서버를 종료합니다. 첫 실행에서는 브라우저를 다운로드합니다. 테스트는 `tests/navigation.e2e.ts`, 설정은 `e2e.config.ts`, 결과와 trace는 `.e2e/`에 있습니다. 기본 E2E는 서버 환경의 `INGREDIENT_DB_PATH`를 비워 가상 샘플을 사용합니다. 실제 DB를 쓰는 E2E는 별도 `e2e.live.config.ts`로 실행합니다. Python 경로는 기본 `.venv/bin/python`이며 Windows/다른 환경에서는 `E2E_PYTHON` 환경변수로 변경합니다. npm 스크립트의 환경변수 표기는 Bash/WSL 기준입니다.

현재 테스트는 메뉴 이동, 복합제 중복 결과, 중복 없음, 성분 미확인, 선택 개수 오류와 알 수 없는 품목, 검색·선택·비교·선택 수정 흐름을 검사합니다. 별도 실제 DB E2E에서 타이레놀·판콜 중복도 확인합니다. 모델/API 키 없이 실행하며 자연어 `agent.act`는 아직 연결하지 않았습니다. AI 조작을 추가할 때는 사용할 모델 공급자와 인증을 별도로 설정합니다. npm 의존성은 테스트용이며 웹서비스 실행에는 필요하지 않습니다.

## 동일성분 중복 확인

`/compare`의 **동일성분 비교 열기**를 누르고 약 2~5개를 선택합니다. 기본 실행은 명시적인 샘플 모드이며 샘플 A와 복합제 B는 가상 성분 하나가 겹칩니다. C는 중복이 없고 D는 성분 미확인입니다. 가상 품목코드는 `SAMPLE-` 접두사로 실제 품목과 구분합니다.

- 비교 로직: `app/services/duplicates.py`
- 자료 읽기: `app/services/ingredient_data.py`
- 입력·결과 화면: `app/templates/duplicates.html`
- DB 스키마: `scripts/ingredient_schema.sql`

성분명 대신 원료코드로 비교하고 복합제의 모든 확인된 유효성분을 검사합니다. 같은 약이나 성분이 반복되어도 자기 자신과 중복으로 세지 않습니다. 미확인·부분 확인 약이 있으면 알려진 중복은 표시하되 검사 완료로 처리하지 않습니다. 알 수 없는 품목도 성분 미확인으로 표시합니다. 염·수화물 등 코드가 다른 성분을 임의로 합치지 않습니다.

실제 데이터 연결은 `INGREDIENT_DB_PATH`에 전용 SQLite 파일 경로를 지정합니다. DB에는 스키마에 맞춘 품목·유효성분·출처·기준일이 있어야 합니다. 기본값이 0인 `ingredients_complete`는 해당 품목의 모든 유효성분을 검증한 경우에만 1로 설정합니다. 출처와 기준일은 `ingredient_metadata`의 `id=1` 행에 기록합니다. 원료코드와 첨가제 제외 여부는 수집 담당자가 검증해야 합니다. DB는 읽기 전용으로 열며 지정 파일 없음·스키마 오류·출처 누락은 조회 실패로 처리합니다. API 실패나 빈 응답을 완료 자료로 넣으면 안 됩니다.

```bash
INGREDIENT_DB_PATH=/absolute/path/ingredients.db .venv/bin/python -m uvicorn app.main:app --reload
.venv/bin/python -m unittest discover -s tests -p 'test_*.py'
npm run test:e2e
```

검증 기록: 비교 로직·SQLite 읽기·수집 응답 검증·CSV 적재·성분 대조 단위 테스트 13개, 가상 샘플 Chromium E2E 6개, 실제 DB E2E 1개 통과. 08 API 인증 호출·필드·Item_seq 필터와 10개 품목의 원본→CSV→DB 연결을 확인했습니다. 의약품안전나라 공개 상세 페이지에서 표본 10품목의 식별정보·성분명·원료코드·단위까지 추가 대조했습니다. 전체 대상 수집·갱신·런타임 API 캐시는 후속 작업입니다. 독립 화면은 DB에 있는 전체 품목을 체크박스로 표시하므로 대규모 목록 연결 전 검색·페이지 처리가 필요합니다.

## 실제 데이터 연결 준비

현재 08 버전 인증 호출과 실제 응답의 `ITEM_SEQ`, `MTRAL_CODE`, `MTRAL_NM` 및 품목 필터 `Item_seq`를 확인했습니다. `collect_ingredients.py`는 원본만 저장하며 자동으로 원본을 유효성분으로 확정하거나 DB 완료 표시를 하지 않습니다.

1. [의약품 제품 허가정보](https://www.data.go.kr/data/15095677/openapi.do)를 활용신청하고 공식 주성분 오퍼레이션 URL과 요청·응답 명세를 확인합니다. 키 설정은 위 [API 키 설정](#api-key-setup)을 따릅니다.
2. `MFDS_INGREDIENT_ENDPOINT`에 공식 HTTPS URL을 설정하고 아래 명령으로 1개 페이지를 탐색합니다. 실패 시 인증키나 요청 URL을 로그에 출력하지 않습니다.

```bash
.venv/bin/python scripts/collect_ingredients.py --rows 1 --max-pages 1
```

3. 실제 응답에서 품목코드·원료코드·성분명과 첨가제 제외, 일반의약품 여부, 수집 범위를 확인합니다. `totalCount`를 보고 페이지 수를 정한 뒤 새 원본 폴더에서 `--rows 100 --max-pages N`으로 수집합니다. 동일 endpoint·페이지 크기의 기존 원본은 재사용해 이어받습니다. 갱신 수집은 새 `--out` 폴더를 쓰세요. API 갱신으로 전체 건수가 바뀌면 수집을 중단합니다.
4. 원본을 검증한 뒤 아래 형식의 UTF-8 CSV 두 개로 정리합니다. 08 API의 자동 매핑·검증은 아래 `sync_ingredient_subset.py`로 수행할 수 있습니다. 확인 완료 여부를 모르면 `ingredients_complete`는 반드시 0입니다. 주성분 CSV에는 확인된 유효성분만 넣고 첨가제를 제외합니다. 품목 목록은 검증한 일반의약품 대상만 포함합니다.

| CSV | 필수 열 |
|---|---|
| 품목 목록 | `item_seq,name,ingredients_complete` (완전성 0 또는 1) |
| 유효성분 | `item_seq,ingredient_code,ingredient_name` |

```bash
.venv/bin/python scripts/import_ingredients.py --drugs data/drugs.csv --ingredients data/ingredients.csv --source '검증한 원천과 수집 범위' --as-of YYYY-MM-DD --output data/ingredients.db
INGREDIENT_DB_PATH=data/ingredients.db .venv/bin/python -m uvicorn app.main:app --reload
```

적재는 필수 값, 미연결 품목, 품목·성분 중복, 원료코드별 이름 충돌, 잘못된 확인 완료 표시를 거부합니다. 검증 후 임시 DB를 완성해 기존 DB를 교체하므로 실패한 적재가 기존 DB를 덮어쓰지 않습니다. `pages_complete`는 원본 페이지 수집 완료만 뜻하며 유효성분 검증 완료와 다릅니다. 실제 자료의 완전성 판단과 표본 대조 기록은 별도로 남겨야 합니다.

검색 화면은 현재 성분 DB의 제품명만 검색합니다. 모든 검색 단어가 제품명에 포함돼야 하며 최초 50개를 표시합니다. 선택 최대 5개는 검색 폼에서도 제한합니다. e약은요의 효능 검색·상세조회와 연결하는 작업은 검색 담당자와 조율합니다.

## 08 API 실제 데이터 검증 (2026-10-07)

서비스 주소는 `https://apis.data.go.kr/1471000/DrugPrdtPrmsnInfoService08`입니다. `getDrugPrdtPrmsnDtlInq08`의 `item_name`으로 허가 상세를 검색하고, 정상·일반의약품·수출 전용 제외 조건에 맞는 품목을 선택합니다. 주성분은 `getDrugPrdtMcpnDtlInq08`에 **대소문자가 구분되는 `Item_seq`**를 전달해 정확 조회합니다. 기존 07 주소 호출은 인증 오류가 났고 08 주소에서는 정상 응답을 확인했습니다. 근거: [공식 API 안내](https://www.data.go.kr/data/15095677/openapi.do)와 로컬 원본 `data/raw/subset08/`.

```bash
.venv/bin/python scripts/sync_ingredient_subset.py --term 타이레놀 --term 판콜 --limit 10
E2E_TELEMETRY_DISABLED=1 npx e2e run --config e2e.live.config.ts
```

`sync_ingredient_subset.py`는 제한한 일부 품목만 수집합니다. 각 품목의 주성분 페이지 수집 완료, 응답 품목코드 일치, 원료코드·원료명 누락을 확인하고 허가 상세의 `MATERIAL_NAME` 성분명 목록과 주성분의 `MTRAL_NM`을 공백·대소문자만 정규화해 대조합니다. 대조되지 않은 원료는 비교 자료에 포함하지 않고 해당 약을 미확인으로 남깁니다. 성분명을 임의로 동의어로 바꾸거나 염·수화물·과립의 다른 코드를 합치지 않습니다. 동일 원료가 층별·내수/수출별로 반복되면 원료코드는 한 번만 비교합니다. 검증 기록은 `data/raw/subset08/normalized/verification.json`에 저장합니다.

현재 타이레놀 7개와 판콜 3개, 합계 10개 일반의약품·26개 품목별 원료코드를 적재했습니다. 10개 모두 허가 상세의 성분명 집합과 주성분 응답이 대조됐습니다. 전체 주성분 API의 탐색 응답은 125,678행이지만 전체 수집하지 않았습니다. 화면 출처에도 검색한 일부 10개 품목 범위를 표시합니다. 의약품안전나라 공개 상세 HTML 표본 대조 기록은 아래에 있습니다.

실제 DB E2E는 검색에서 타이레놀정500밀리그람(`202106092`)과 판콜에스내복액(`198900672`)을 선택해 원료코드 `M040353` 아세트아미노펜 중복을 확인합니다. 이 테스트에는 로컬 실제 DB가 필요하고 DB가 없으면 실패합니다. 기본 E2E는 인증키·실제 DB 없이 실행됩니다. 원본·DB·인증키는 Git에서 제외합니다.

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

최종 검증: 단위 테스트 15개 통과. 이번 변경은 검증 스크립트와 기록이며 제품 실행 코드 변경은 없습니다. 기본 E2E 6개·실제 DB E2E 1개의 기존 통과 기록은 유지하고, 이번에는 재실행하지 않았습니다.
