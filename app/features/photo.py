import base64
import http.client
import io
import json
import tempfile
import time
import urllib.request
from pathlib import Path
from threading import Lock

import numpy as np
import onnxruntime as ort
from fastapi import APIRouter, File, Request, UploadFile
from fastapi.responses import HTMLResponse
from PIL import Image, UnidentifiedImageError

from app.views import templates

router = APIRouter()

MODEL_DIR = Path(__file__).resolve().parent.parent / "models"

# 모델은 Hugging Face에서 받습니다. 처음 필요할 때 한 번만 받고, 이후에는 로컬 파일을 씁니다.
# - MODEL_REVISION: 사용할 모델 버전(태그). 바꾸면 로컬 파일 이름도 바뀌어 새 버전을 자동으로 받습니다.
# - labels.json: 모델 출력 순서(class_names)와 한글 표시 이름(korean). 모델과 같은 버전을 함께 받습니다.
HF_REPO = "Minzunea/skin-classifier"
MODEL_REVISION = "v1"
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
        _last_download_failure = time.monotonic()


def download_model():
    download(f"{HF_BASE}/skin_classifier.onnx", MODEL_PATH)
    download(f"{HF_BASE}/labels.json", LABELS_PATH)

IMAGE_SIZE = 224
TOP_K = 3
MIN_CONFIDENCE = 0.5
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 50_000_000  # 압축이 잘 되는 작은 파일이 메모리에서 수백 MB로 풀리는 것을 막음. 5천만 화소 휴대폰 사진까지 허용.
ALLOWED_TYPES = {"image/jpeg", "image/png"}
# MPO: 사진 여러 장을 담은 JPEG(일부 휴대폰). Pillow가 JPEG가 아닌 MPO로 알려 줌.
IMAGE_MIME_TYPES = {"JPEG": "image/jpeg", "MPO": "image/jpeg", "PNG": "image/png"}

PAGE_CONTEXT = {"active": "photo", "title": "사진 분류", "description": "피부 사진의 분류 후보를 확인하는 공간입니다."}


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
                labels = [info["korean"].get(name, name) for name in info["class_names"]]
                session = ort.InferenceSession(str(MODEL_PATH), providers=["CPUExecutionProvider"])
                _model = (session, labels)
        return _model


def classify(image: Image.Image):
    session, labels = load_model()
    # 학습과 같은 전처리: 비율 무시 224×224 bicubic 리사이즈, 0~255 RGB 그대로 (EfficientNet 내부에서 정규화)
    resized = image.convert("RGB").resize((IMAGE_SIZE, IMAGE_SIZE), Image.BICUBIC)
    batch = np.asarray(resized, dtype=np.float32)[np.newaxis, ...]
    probs = session.run(None, {session.get_inputs()[0].name: batch})[0][0]
    if len(probs) != len(labels):
        raise ValueError(f"모델 출력 {len(probs)}개, labels.json 라벨 {len(labels)}개")
    top = np.argsort(probs)[::-1][:TOP_K]
    return [{"label": labels[i], "prob": float(probs[i])} for i in top]


def render(request: Request, **context):
    return templates.TemplateResponse(
        request=request,
        name="photo.html",
        context={**PAGE_CONTEXT, "model_ready": load_model() is not None, **context},
    )


@router.get("/photo", response_class=HTMLResponse)
def page(request: Request):
    return render(request)


@router.post("/photo", response_class=HTMLResponse)
def predict(request: Request, image: UploadFile | None = File(None)):
    # Pillow·ONNX·다운로드는 동기 작업이므로 FastAPI의 스레드 풀에서 처리합니다.
    if image is None or not image.filename:
        return render(request, error="사진을 선택해 주세요.")
    if image.content_type not in ALLOWED_TYPES:
        return render(request, error="JPEG 또는 PNG 사진만 올릴 수 있습니다.")

    data = image.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        return render(request, error="10MB 이하의 사진만 올릴 수 있습니다.")

    try:
        picture = Image.open(io.BytesIO(data))
        if picture.format not in IMAGE_MIME_TYPES:
            picture.close()
            return render(request, error="JPEG 또는 PNG 사진만 올릴 수 있습니다.")
        if picture.width * picture.height > MAX_PIXELS:
            picture.close()
            return render(request, error="사진 해상도가 너무 큽니다. 5천만 화소 이하의 사진을 올려 주세요.")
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
    preview = f"data:{IMAGE_MIME_TYPES[picture.format]};base64,{base64.b64encode(data).decode()}"
    return render(
        request,
        results=results,
        uncertain=results[0]["prob"] < MIN_CONFIDENCE,
        preview=preview,
    )
