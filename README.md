# 피부약 찾으세요 · 웹 틀

FastAPI 한 앱이 Jinja2로 HTML을 렌더링하고 CSS도 제공합니다. 별도 프론트 서버나 프론트 빌드 과정이 없습니다.

약 검색(`/`), 약 상세조회(`/drug/{품목기준코드}`), 사진 분류(`/photo`), 약 비교(`/compare`) 화면을 제공합니다. 약 검색은 e약은요 API로 이름·증상 검색과 상세조회, 비교할 약 선택까지 동작합니다. 약 비교 화면의 비교 로직은 담당자별로 진행 중입니다.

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

## API 키 설정

약 검색은 공공데이터포털의 **의약품개요정보(e약은요)** API를 사용합니다. 키 없이도 실행되며, 이때는 표본 자료 몇 건으로만 검색합니다. 실제 조회를 하려면 키를 발급해 저장소 루트의 `.env`에 넣습니다.

```text
MFDS_API_KEY=발급받은_일반_인증키
```

[공공데이터포털](https://www.data.go.kr)에서 "의약품개요정보(e약은요)"를 검색해 활용신청한 뒤 **일반 인증키(Decoding)** 를 넣습니다. Encoding 키를 넣어도 동작합니다. 쉘 환경변수가 있으면 그 값이 `.env`보다 우선합니다.

`MFDS_API_KEY`는 성분 자료 수집 스크립트와 같은 변수입니다. 두 곳이 같은 값을 쓰므로 키를 한 번만 설정하면 됩니다.

`.env`와 인증키는 저장소에 넣지 않습니다(`.gitignore`에 포함). 키를 바꾼 뒤에는 서버를 다시 시작합니다.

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
    │   ├── compare.py
    │   ├── contraindications.py
    │   └── duplicates.py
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
    │       ├── selection.html
    │       ├── contraindications.html
    │       └── duplicates.html
    └── static/
        └── style.css
```

## 화면과 서버를 함께 개발하는 방식

브라우저가 FastAPI 경로에 요청하면 Python에서 데이터를 처리하고 Jinja2 템플릿에 전달해 완성된 HTML을 반환합니다. 공통 레이아웃은 `base.html`에 있고 CSS도 같은 서버에서 제공합니다. 담당자가 자기 기능의 입력부터 결과 화면까지 함께 구현하는 방식입니다.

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
| 비교 화면 조립·공유 선택 영역 | `compare.py` | `compare.html`, `compare/selection.html` |
| 병용금기 | `contraindications.py` | `compare/contraindications.html` |
| 동일성분 중복 | `duplicates.py` | `compare/duplicates.html` |

담당자는 자기 Python 파일에 요청 처리와 로직을, 대응하는 템플릿에 화면을 추가합니다. 새 요청 경로도 자기 파일의 `router`에 등록하면 되므로 `main.py`를 수정할 필요가 없습니다. 약 상세조회 화면과 경로는 아직 없습니다. 검색 담당자가 해당 파일에서 추가하면 됩니다.

비교 화면은 선택 영역과 두 기능 템플릿을 include로 조립합니다. 병용금기와 동일성분 담당자는 각각 자기 블록만 수정합니다. `/compare/contraindications`와 `/compare/duplicates`에서는 해당 블록만 렌더링해 확인할 수 있습니다(공통 레이아웃·CSS 없는 HTML 조각). 결과 처리 경로는 아직 없으며 두 담당자가 각각 추가합니다.

`main.py`, `views.py`, `base.html`, `style.css`, 비교 화면 조립과 선택 영역은 공통 파일입니다. 수정 전 팀원과 조율합니다. 선택 목록의 전달 형식과 DB 연결은 아직 정하지 않았으며, 실제 기능 연결 전에 합의해야 합니다. 현재는 블록마다 별도 입력·결과 처리를 개발할 수 있는 파일 경계만 마련했습니다.

기능을 추가할 때 Python 로직의 결과를 템플릿에 전달하면 됩니다. 부분 갱신이 필요해질 때만 JavaScript 등을 추가합니다.

## 담당 기능 개발 순서

1. 실행 후 자기 기능 화면이 열리는지 확인합니다.
2. 자기 템플릿에 입력 폼과 결과 영역을 만듭니다. 준비가 된 입력과 버튼의 `disabled`를 제거하고 폼의 `action`과 `method`를 자기 처리 경로에 연결합니다.
3. 자기 Python 파일의 `router`에 GET/POST 경로를 추가합니다. 화면 안에 폼을 두고 같은 FastAPI 앱으로 요청합니다.
4. 샘플 데이터로 화면과 로직을 먼저 연결합니다. 이후 담당 공공 API·DB·모델을 연결하고 정상/빈 결과/오류를 확인합니다. 파일·폼 처리를 추가하면 `python-multipart` 등 필요한 의존성도 기록합니다.
5. `templates.TemplateResponse(request=request, name="…html", context={"결과변수": 결과})`로 데이터를 넘기고 템플릿에서 표시합니다. 비교 기능은 두 블록을 각각 별도 요청·결과 영역으로 처리하도록 구현합니다. 처음에는 별도 결과 페이지를 추가해도 됩니다.
6. 실행 방법, 새 의존성, 입력·결과와 확인 기록을 담당 작업에 남깁니다. 의존성을 추가하면 `requirements.txt`와 고정 버전 목록을 함께 갱신합니다.

공통 DB·선택 목록 형식은 협의가 필요하지만, 다른 기능의 구현을 기다릴 필요 없이 자기 기능은 샘플 입력으로 시작할 수 있습니다. 현재 공유 선택 목록의 실제 유지 기능도 미구현입니다. API 키, DB, 데이터 원본, 모델 파일은 공유 코드에 넣지 않습니다.

GitHub 저장소: https://github.com/sangjaepark0000/skin-medicine-finder

ZIP은 최초 시작본입니다. 이후 수정은 저장소를 기준으로 기능별 브랜치와 PR로 합칩니다.

```bash
git switch -c feature/duplicates
# 자기 기능 파일을 수정하고 실행 확인
git add app/features/duplicates.py app/templates/compare/duplicates.html
git commit -m "Implement ingredient duplicate check"
git push -u origin feature/duplicates
```

위 예시는 동일성분 담당용입니다. 각자 자기 기능 이름과 파일로 바꾸고 GitHub에서 `main` 대상 PR을 만듭니다.

## 서버 실행

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

위 명령은 단일 웹 프로세스를 실행합니다. 실제 외부 배포의 HTTPS와 프로세스 관리는 배포 환경에서 설정합니다.
