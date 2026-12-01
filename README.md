# 피부약 찾으세요

피부 사진으로 증상 후보를 확인하고, 관련 일반의약품을 찾아 함께 쓸 약과 비교하는 웹 서비스입니다. 분류 결과와 비교 결과는 의학적 진단이나 복용 판단이 아닙니다.

FastAPI 한 앱이 Jinja2로 HTML을 렌더링하고 CSS·JS도 함께 제공합니다. 별도 프론트 서버나 빌드 과정이 없습니다.

- 팀 연결 기준과 병목 공유: [docs/integration.md](docs/integration.md) (확정 기준은 `main`의 문서와 구현)
- 사용자 흐름 설계: [docs/ux-flows.md](docs/ux-flows.md), [화면 시안](docs/prototype/index.html)

## 기능

| 경로 | 기능 | 사용하는 자료 |
|---|---|---|
| `/` | 약 검색 (약 이름·증상 효능) | 식약처 e약은요 API |
| `/drug/{품목기준코드}` | 약 상세 (효능·용법·주의사항 등) | 식약처 e약은요 API |
| `/photo` | 피부 사진 분류 → 관련 약 목록 | 사진 분류 모델(ONNX), e약은요 효능 검색 |
| `/compare` | 선택한 약의 동일성분 중복·병용금기 확인 | 허가 상세·주성분 API, `data/dur/dur_mapping.json` |
| `/cabinet` | 내 상비약함: 등록한 약의 유효기간 관리 | 없음 (브라우저 `localStorage`만 사용) |

- 선택한 약은 URL의 반복 `item_seq`로 화면 사이에 전달됩니다. 최대 5개까지 고를 수 있고, 비교는 2~5개일 때 실행됩니다. 계정이나 서버 저장소에는 저장하지 않습니다.
- 내 상비약함은 검색·사진 분류·약 비교 화면의 "상비약함에 추가" 버튼으로 등록합니다. 등록 목록과 유효기간은 **이 기기의 이 브라우저**(`localStorage`)에만 저장되며 서버로 전송되지 않습니다. 기기나 브라우저를 바꾸면 동기화되지 않고, 시크릿 모드는 탭을 닫으면 사라집니다.
- `/cabinet`에서도 식약처 품목기준코드가 있는 항목(검색·사진 분류에서 추가한 것)은 "비교하기"로 선택해 `/compare`로 보낼 수 있습니다. 수동 등록(이름만 직접 입력)한 항목은 품목기준코드가 없어 비교 대상이 될 수 없습니다.
- 전체 품목 DB나 캐시 DB는 쓰지 않고 필요할 때 공식 API를 조회합니다. API 키가 없으면 같은 품목코드의 고정 샘플로 실행됩니다.

## 실행

```bash
git clone https://github.com/sangjaepark0000/skin-medicine-finder.git
cd skin-medicine-finder
```

Windows PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

macOS/Linux:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock.txt
python -m uvicorn app.main:app --reload
```

브라우저에서 http://127.0.0.1:8000 으로 접속합니다. 처음 `/photo`를 열 때 분류 모델(약 87MB)을 내려받으므로 인터넷이 필요합니다.

`requirements.txt`는 의존성 범위, `requirements.lock.txt`는 실행을 확인한 고정 버전 목록입니다(Python 3.14에서 확인). 의존성을 추가하면 두 파일을 함께 갱신합니다.

<a id="api-key-setup"></a>

## API 키 설정

| 실행 목적 | API 키 |
|---|---|
| 샘플 화면·단위 테스트 | 불필요 |
| 실제 검색·상세·사진 결과의 약 목록·약 비교 | 필요 |
| 공공 API 원본 수집·검증, 병용금기 자료 재생성 | 필요 |

공공데이터포털에서 **의약품개요정보(e약은요)**, **의약품 제품 허가정보**, **DUR 성분정보**를 활용신청하고 발급받은 본인 키를 설정합니다. 화면만 볼 팀원은 키가 없어도 됩니다. 키 값 대신 이 설정 방법을 공유합니다.

1. 저장소 루트에 `.env`가 **없을 때만** `.env.example`을 복사합니다. 기존 `.env`는 덮어쓰지 않습니다.

   ```powershell
   if (!(Test-Path .env)) { Copy-Item .env.example .env }
   ```

   ```bash
   if [ ! -f .env ]; then cp .env.example .env; fi
   chmod 600 .env
   ```

2. `.env`의 `MFDS_API_KEY`에 일반 인증키(Decoding)를 넣습니다. Encoding 키도 앱에서 처리합니다. 아래는 자리표시자이며 주성분 endpoint는 08 주소를 유지합니다.

   ```dotenv
   MFDS_API_KEY=발급받은_인증키
   MFDS_INGREDIENT_ENDPOINT=https://apis.data.go.kr/1471000/DrugPrdtPrmsnInfoService08/getDrugPrdtMcpnDtlInq08
   ```

3. 앱과 스크립트가 `.env`를 자동으로 읽습니다. 같은 이름의 환경변수가 있으면 그 값이 우선합니다. 설정을 바꾸면 서버를 다시 실행합니다.

`.env`, 수집 원본, 모델 파일은 Git에서 제외됩니다. 키는 코드·PR·채팅·스크린샷에 넣지 않습니다.

## 사진 분류

- 모델은 Hugging Face [`Minzunea/skin-classifier`](https://huggingface.co/Minzunea/skin-classifier)에 있습니다. 앱은 `app/features/photo.py`의 `MODEL_REVISION` 태그(현재 `v9_4class`)의 `skin_classifier.onnx`와 `labels.json`을 처음 필요할 때 `app/models/`에 자동으로 받습니다.
- 현재 클래스: 여드름 / 습진·접촉피부염 / 벌레 물림 / 두드러기 (DINOv2 ViT-S 미세조정).
- 앱은 `onnxruntime`으로 추론만 합니다. 클래스 순서와 한글 이름은 모델과 함께 받은 `labels.json`에서 읽습니다.
- 1위 확률이 0.5 미만이면 "증상을 특정하지 못했습니다"와 진료 안내를 보여 주고 약 검색은 숨깁니다.
- 모델을 바꾸려면 Hugging Face에 새 태그로 올린 뒤 `MODEL_REVISION`만 바꿉니다. 학습 코드는 저장소 밖(Colab)에서 관리합니다.
- 학습 데이터(Google SCIN, ACNE04) 조건에 따라 모델은 비영리·학술 목적으로만 사용합니다.

## 약 비교

`/compare`에서 **검사하기**를 누르면 `POST /compare/check`가 선택한 약의 성분을 한 번 조회해 두 결과를 함께 돌려줍니다.

**동일성분 중복** (`app/services/duplicates.py`, `app/services/ingredient_data.py`, `compare/duplicate_result.html`)
- 각 `item_seq`로 허가 상세와 주성분 API를 조회하고, 허가 상세의 `MATERIAL_NAME`과 주성분의 `MTRAL_NM`이 대조되는 원료코드만 비교합니다.
- 복합제의 확인된 유효성분을 모두 검사합니다. 염·수화물 등 코드가 다른 성분은 합치지 않습니다.
- API 실패, 품목 없음, 응답 불완전은 "중복 없음"으로 바꾸지 않고 미확인으로 표시합니다.

**병용금기** (`app/services/dur_api_check.py`, `compare/dur_result.html`)
- 식약처 DUR 성분정보 병용금기 API로 만든 `data/dur/dur_mapping.json`으로 단일·복합 규칙을 판정합니다.
- 판정할 수 없는 규칙이 남으면 검사 완료로 표시하지 않습니다. 함량·용량 조건은 판정하지 않습니다.
- 자료 재생성 방법과 복합 규칙 판정 조건은 [docs/DUR_SETUP.md](docs/DUR_SETUP.md)에 있습니다. 현재 매핑(2026-11-26 생성)은 복합 규칙 706건 중 458건을 판정할 수 있고, 나머지 248건은 미확인으로 표시됩니다.

```powershell
python -m scripts.fetch_dur_api
python -c "from app.services.dur_mapping import main; main()"
python -m unittest discover -s tests -p "test_dur*.py" -v
```

## 파일 구조

```text
skin-medicine-finder/
├── app/
│   ├── main.py               # 앱 설정, 기능 라우터 등록
│   ├── views.py              # 공통 템플릿 설정
│   ├── config.py             # .env 읽기
│   ├── schemas.py            # 공통 상수 (선택 개수 등)
│   ├── features/             # 기능별 요청 처리
│   │   ├── search.py, search_sample.py
│   │   ├── photo.py
│   │   ├── compare.py
│   │   └── cabinet.py        # 정적 셸만 렌더링, 실데이터는 cabinet.js가 localStorage에서 읽음
│   ├── services/             # 기능 로직
│   │   ├── selection.py      # 선택 목록 (item_seq) 공통 처리
│   │   ├── ingredient_data.py, duplicates.py
│   │   └── dur_api_check.py, dur_mapping.py
│   ├── templates/            # base.html, search.html, drug_detail.html, photo.html, photo_drugs.html,
│   │                         # compare.html, compare/duplicate_result.html, compare/dur_result.html, cabinet.html
│   └── static/               # style.css, selection.js, cabinet.js
├── data/dur/dur_mapping.json # 병용금기 매핑
├── scripts/                  # 공공 API 수집·검증 도구
├── docs/                     # 팀 문서, 검증 기록
└── tests/                    # 단위 테스트 (test_*.py), 브라우저 E2E (*.e2e.ts)
```

## 수정 위치

| 기능 | 처리 (`app/features/`) | 화면 (`app/templates/`) |
|---|---|---|
| 약 검색·상세 | `search.py`, `search_sample.py` | `search.html`, `drug_detail.html` |
| 사진 분류 | `photo.py` | `photo.html`, `photo_drugs.html` |
| 약 비교 | `compare.py` | `compare.html`, `compare/duplicate_result.html`, `compare/dur_result.html` |
| 내 상비약함 | `cabinet.py` | `cabinet.html` (로직은 `static/cabinet.js`) |

- 새 요청 경로는 자기 기능 파일의 `router`에 등록하면 되므로 `main.py`를 고칠 필요가 없습니다. 다만 새 기능 자체를 추가할 때는 `main.py`의 라우터 등록 목록을 늘려야 하므로 공통 파일 조율 대상입니다.
- `main.py`, `views.py`, `base.html`, `style.css`, `selection.js`, `services/selection.py`는 공통 파일입니다. 수정 전 팀원과 조율합니다.
- 기능별 담당과 리뷰 연락처는 [docs/integration.md](docs/integration.md)에 있습니다.

## 개발 흐름

최신 `main`에서 기능 브랜치를 만들고, push한 뒤 GitHub에서 `main` 대상 PR을 만듭니다.

```bash
git switch main && git pull
git switch -c feature/기능이름
# 수정하고 실행·테스트 확인
git add 바꾼_파일
git commit -m "feat: 변경 요약"
git push -u origin feature/기능이름
```

## 테스트

단위 테스트 (네트워크·API 키·실제 모델 없이 실행):

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

브라우저 E2E (Node.js 24.8 이상 또는 22.22.3 이상인 22):

```bash
npm ci
npm run test:e2e
```

내 상비약함 상태 분류 로직 (Node 내장 테스트러너, 설치 없이 실행):

```bash
node --test tests/test_cabinet_status.cjs
```

- 러너가 FastAPI를 빈 포트에서 띄우고 Chromium으로 확인한 뒤 종료합니다. 설정은 `e2e.config.ts`, 결과는 `.e2e/`에 있습니다.
- 테스트: `navigation.e2e.ts`(메뉴 이동), `search-integration.e2e.ts`(검색·선택·비교), `photo-flow.e2e.ts`(사진 결과와 상세 사이 선택 유지).
- `MFDS_API_KEY`를 비워 고정 샘플을 사용합니다. Python 경로는 기본 `.venv/bin/python`이며 Windows에서는 `E2E_PYTHON` 환경변수로 바꿉니다. npm 스크립트의 환경변수 표기는 Bash/WSL 기준입니다.

## 배포 실행

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

단일 웹 프로세스를 실행합니다. 외부 배포의 HTTPS와 프로세스 관리는 배포 환경에서 설정합니다.

## 문서

- [docs/integration.md](docs/integration.md): 기능 연결 기준, 담당·리뷰 연락처
- [docs/ux-flows.md](docs/ux-flows.md): 사용자 흐름
- [docs/DUR_SETUP.md](docs/DUR_SETUP.md): 병용금기 자료와 검사
- [docs/ingredient-verification.md](docs/ingredient-verification.md): 성분 자료 검증 기록 (08 API, 의약품안전나라 표본 대조)
- `docs/label-research.md`, `docs/label-product-research.md`: 분류 라벨별 제품 조사
