import base64
import hashlib
import http.client
import io
import json
import tempfile
import time
import urllib.request
from urllib.parse import quote, urlencode
from pathlib import Path
from threading import Lock

import numpy as np
import onnxruntime as ort
import httpx
from fastapi import APIRouter, File, Request, UploadFile
from fastapi.responses import HTMLResponse
from PIL import Image, ImageOps, UnidentifiedImageError

from app.views import templates
from app.features import search
from app.schemas import MAX_SELECTED_ITEMS
from app.services.selection import selected_items, selection_url

router = APIRouter()

MODEL_DIR = Path(__file__).resolve().parent.parent / "models"

# 모델은 Hugging Face에서 받습니다. 처음 필요할 때 한 번만 받고, 이후에는 로컬 파일을 씁니다.
# - MODEL_REVISION: 사용할 모델 버전(태그). 바꾸면 로컬 파일 이름도 바뀌어 새 버전을 자동으로 받습니다.
# - labels.json: 모델 출력 순서(class_names)와 한글 표시 이름(korean). 모델과 같은 버전을 함께 받습니다.
HF_REPO = "Minzunea/skin-classifier"
MODEL_REVISION = "v9_4class"
HF_BASE = f"https://huggingface.co/{HF_REPO}/resolve/{MODEL_REVISION}"
MODEL_PATH = MODEL_DIR / f"skin_classifier-{MODEL_REVISION}.onnx"
LABELS_PATH = MODEL_DIR / f"labels-{MODEL_REVISION}.json"
DOWNLOAD_TIMEOUT = 60  # 초
RETRY_AFTER = 300  # 다운로드 실패 후 이 시간(초) 동안은 다시 시도하지 않음.

_last_download_failure = None


def download(url, path):
    global _last_download_failure
    if path.exists():
        return
    if _last_download_failure is not None and time.monotonic() - _last_download_failure < RETRY_AFTER:
        return
    tmp_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        # 프로세스가 여러 개여도 서로의 임시 파일을 덮어쓰지 않습니다.
        with urllib.request.urlopen(url, timeout=DOWNLOAD_TIMEOUT) as response:
            with tempfile.NamedTemporaryFile(
                dir=path.parent, prefix=f".{path.name}.", suffix=".part", delete=False,
            ) as f:
                tmp_path = Path(f.name)
                f.write(response.read())
        # 완전히 쓰고 닫은 파일만 모델 경로에 공개합니다.
        tmp_path.replace(path)
    # 인터넷 연결 없음, 응답이 중간에 끊김(IncompleteRead는 OSError가 아님) 등: 앱은 "모델 미설치" 안내를 보여줌
    except (OSError, http.client.HTTPException):
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        # 동시에 받은 다른 요청이 먼저 완성본을 올렸으면(Windows에서는 이때 replace가 거부됨) 실패가 아니다.
        if not path.exists():
            _last_download_failure = time.monotonic()


def download_model():
    download(f"{HF_BASE}/skin_classifier.onnx", MODEL_PATH)
    download(f"{HF_BASE}/labels.json", LABELS_PATH)

IMAGE_SIZE = 224
TOP_K = 3
MIN_CONFIDENCE = 0.5
MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 2억 화소 휴대폰 JPEG도 대부분 들어감. 모델에는 어차피 줄여서 넣음.
# PNG는 줄여서 풀 수 없어, 압축이 잘 되는 작은 파일이 메모리에서 수백 MB로 풀리는 것을 막음.
MAX_PNG_PIXELS = 50_000_000
# JPEG는 이 크기 이상으로만 줄여서 풂(1/2·1/4·1/8). 1024px 이상 남겨 224 리사이즈 결과를 학습 때와 가깝게 유지.
JPEG_DECODE_SIZE = 1024
PREVIEW_SIZE = 640
# Pillow 기본 한도(약 1.8억 화소)는 2억 화소 JPEG를 열기 전에 막음. PNG는 위 MAX_PNG_PIXELS가 따로 막음.
Image.MAX_IMAGE_PIXELS = 250_000_000
# 형식은 브라우저가 보내는 content_type이 아니라 파일 내용으로 판단. MPO: 사진 여러 장을 담은 JPEG(일부 휴대폰).
IMAGE_FORMATS = {"JPEG", "MPO", "PNG"}

PAGE_CONTEXT = {"active": "photo", "title": "사진 분류", "description": "피부 사진의 분류 후보를 확인하는 공간입니다."}

# PR #10의 검색어 연결을 사용한다. 정상 피부에는 검색을 연결하지 않는다.
# insect_bite는 단순 "벌레" 검색 시 근육통 파스(에어신신파스 등)가 최상단에 섞이므로 식약처 허가 표현 "벌레물린데"를 사용한다.
SEARCH_TERMS = {"acne": "여드름", "eczema_dermatitis": "습진", "insect_bite": "벌레물린데", "urticaria": "두드러기", "urticaria_insect_bite": "두드러기"}
PHOTO_RESULT_LIMIT = 5
EFFICACY_SUMMARY_LIMIT = 90
DRUG_CACHE_SECONDS = 7 * 24 * 60 * 60
_drug_cache = {}
_drug_cache_lock = Lock()


def _search_api_page(term, api_page):
    key_digest = hashlib.sha256(search.api_key().encode()).digest()
    cache_key = (term, api_page, key_digest)
    with _drug_cache_lock:
        now = time.monotonic()
        entry = _drug_cache.get(cache_key)
        if entry and now - entry[0] < DRUG_CACHE_SECONDS:
            return entry[1]
    result = search.request_items("efcyQesitm=" + quote(term), page=api_page)
    with _drug_cache_lock:
        entry = _drug_cache.get(cache_key)
        if entry and time.monotonic() - entry[0] < DRUG_CACHE_SECONDS:
            return entry[1]
        if len(_drug_cache) >= 128:
            _drug_cache.pop(next(iter(_drug_cache)))
        _drug_cache[cache_key] = (time.monotonic(), result)
        return result


def pagination(current, total):
    visible = sorted({1, total, *range(max(1, current - 2), min(total, current + 2) + 1)})
    pages = []
    for number in visible:
        if pages and number - pages[-1] > 1:
            pages.append(None)
        pages.append(number)
    return pages


def _efficacy_summary(item, limit=EFFICACY_SUMMARY_LIMIT):
    text = " ".join((item.get("efcyQesitm") or "").split())
    if len(text) <= limit:
        return text
    return text[:limit - 1].rstrip() + "…"


def related_drugs(label_id, page=1):
    term = SEARCH_TERMS.get(label_id)
    if not term:
        return None
    result = {"term": term, "items": [], "total": 0, "sample": not bool(search.api_key()),
              "error": None, "page": page, "label_id": label_id, "has_next": False}
    try:
        if search.api_key():
            # 검색 API는 30건 단위로 제공하므로 페이지마다 가져온 뒤 5건씩 표시한다.
            api_page = (page - 1) * PHOTO_RESULT_LIMIT // search.MAX_RESULTS + 1
            offset = (page - 1) * PHOTO_RESULT_LIMIT % search.MAX_RESULTS
            items, total = _search_api_page(term, api_page)
            items = items[offset:offset + PHOTO_RESULT_LIMIT]
        else:
            items, total = search.sample_search("efcyQesitm", term)
            items = items[(page - 1) * PHOTO_RESULT_LIMIT:page * PHOTO_RESULT_LIMIT]
        result["items"] = [
            {**item, "efficacy": _efficacy_summary(item), "check_url": "/?" + urlencode({"item_seq": item["itemSeq"]})}
            for item in items[:PHOTO_RESULT_LIMIT]
        ]
        result["total"] = total
        result["has_next"] = page * PHOTO_RESULT_LIMIT < int(total)
        page_count = (int(total) + PHOTO_RESULT_LIMIT - 1) // PHOTO_RESULT_LIMIT
        result["pages"] = pagination(page, page_count) if page_count else []
    except (httpx.HTTPError, ValueError, KeyError):
        result["error"] = "약 정보를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요."
    return result


@router.get("/photo/drugs", response_class=HTMLResponse)
def drug_page(request: Request, label: str, page: int = 1):
    if label not in SEARCH_TERMS or not 1 <= page <= 2000:
        return HTMLResponse("잘못된 검색 요청입니다.", status_code=400)
    return templates.TemplateResponse(request=request, name="photo_drugs.html",
                                      context={"related": related_drugs(label, page)})


_model = None
_model_lock = Lock()


def load_model():
    """ONNX 세션과 라벨(모델 출력 순서의 한글 이름)을 함께 로드합니다. 둘 중 하나라도 없으면 None."""
    # 로드에 성공했을 때만 캐시하므로 모델 파일을 나중에 넣어도 서버 재시작 없이 인식합니다.
    global _model
    # 동시 요청에서는 다운로드부터 세션 생성까지 한 번만 수행합니다.
    with _model_lock:
        if _model is None:
            download_model()
            if MODEL_PATH.exists() and LABELS_PATH.exists():
                info = json.loads(LABELS_PATH.read_text(encoding="utf-8"))
                labels = [
                    {"cls": name, "label": info["korean"].get(name, name)}
                    for name in info["class_names"]
                ]
                session = ort.InferenceSession(str(MODEL_PATH), providers=["CPUExecutionProvider"])
                _model = (session, labels)
        return _model


def classify(image: Image.Image):
    session, labels = load_model()
    # 학습과 같은 전처리: 비율 무시 224×224 bicubic 리사이즈, 0~255 RGB 그대로 (정규화는 모델 내부에서)
    resized = image.convert("RGB").resize((IMAGE_SIZE, IMAGE_SIZE), Image.BICUBIC)
    batch = np.asarray(resized, dtype=np.float32)[np.newaxis, ...]
    probs = session.run(None, {session.get_inputs()[0].name: batch})[0][0]
    if len(probs) != len(labels):
        raise ValueError(f"모델 출력 {len(probs)}개, labels.json 라벨 {len(labels)}개")
    top = np.argsort(probs)[::-1][:TOP_K]
    return [{**labels[i], "prob": float(probs[i])} for i in top]


def render(request: Request, **context):
    selected = selected_items(request)[:MAX_SELECTED_ITEMS]
    return templates.TemplateResponse(
        request=request,
        name="photo.html",
        context={**PAGE_CONTEXT, "model_ready": load_model() is not None,
                 "selected": selected, "max_selected_items": MAX_SELECTED_ITEMS,
                 "photo_url": selection_url("/photo", selected),
                 "search_url": selection_url("/", selected),
                 "compare_url": selection_url("/compare", selected), **context},
    )


@router.get("/photo", response_class=HTMLResponse)
def page(request: Request):
    return render(request)


@router.post("/photo", response_class=HTMLResponse)
def predict(request: Request, image: UploadFile | None = File(None)):
    # Pillow·ONNX·다운로드는 동기 작업이므로 FastAPI의 스레드 풀에서 처리합니다.
    if image is None or not image.filename:
        return render(request, error="사진을 선택해 주세요.")

    data = image.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        return render(request, error="50MB 이하의 사진만 올릴 수 있습니다.")

    try:
        picture = Image.open(io.BytesIO(data))
        if picture.format not in IMAGE_FORMATS:
            picture.close()
            return render(request, error="JPEG 또는 PNG 사진만 올릴 수 있습니다.")
        if picture.format == "PNG" and picture.width * picture.height > MAX_PNG_PIXELS:
            picture.close()
            return render(request, error="PNG 사진의 해상도가 너무 큽니다. JPEG로 올리거나 5천만 화소 이하로 줄여 주세요.")
        if picture.format != "PNG":
            picture.draft("RGB", (JPEG_DECODE_SIZE, JPEG_DECODE_SIZE))
        picture.load()
    # ValueError: 조작된 PNG(큰 압축 iCCP 등)에서 Pillow가 내는 오류
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        return render(request, error="사진 파일을 읽을 수 없습니다. 다른 파일을 선택해 주세요.")

    if load_model() is None:
        return render(request)  # 템플릿 상단이 "모델을 내려받지 못했습니다" 안내를 보여 줌

    try:
        results = classify(picture)
    except ValueError:
        return render(request, error="모델과 labels.json이 맞지 않습니다. 같은 버전의 두 파일을 함께 넣어 주세요.")
    # 원본을 그대로 넣으면 50MB 사진의 응답이 약 67MB가 되므로 축소본을 보여 줌.
    # 재인코딩하면 EXIF 회전 정보가 빠지므로 미리보기에만 회전을 적용(모델 입력은 학습과 같게 회전 없이 유지).
    thumbnail = ImageOps.exif_transpose(picture).convert("RGB")
    thumbnail.thumbnail((PREVIEW_SIZE, PREVIEW_SIZE))
    buffer = io.BytesIO()
    thumbnail.save(buffer, format="JPEG", quality=85)
    preview = f"data:image/jpeg;base64,{base64.b64encode(buffer.getvalue()).decode()}"
    uncertain = results[0]["prob"] < MIN_CONFIDENCE
    related = None if uncertain else related_drugs(results[0].get("cls"))
    return render(
        request,
        results=results,
        uncertain=uncertain,
        related=related,
        preview=preview,
    )
