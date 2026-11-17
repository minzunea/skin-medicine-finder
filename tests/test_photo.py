import asyncio
import io
import json
import struct
import tempfile
import threading
import unittest
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import httpx
from PIL import Image

from app.features import photo
from app.main import app


def image_bytes(format="PNG"):
    data = io.BytesIO()
    Image.new("RGB", (32, 32), (200, 100, 100)).save(data, format=format)
    return data.getvalue()


def oversized_pixel_png():
    def chunk(kind, data):
        checksum = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 20000, 10000, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b""))
        + chunk(b"IEND", b"")
    )


class PhotoRequests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        model = patch.object(photo, "load_model", return_value=(object(), ["test"]))
        model.start()
        self.addCleanup(model.stop)
        classification = patch.object(photo, "classify", return_value=[
            {"cls": "acne", "label": "여드름", "prob": 0.6},
            {"cls": "eczema_dermatitis", "label": "습진·접촉피부염", "prob": 0.3},
            {"cls": "normal", "label": "정상 피부", "prob": 0.1},
        ])
        self.classify = classification.start()
        self.addCleanup(classification.stop)
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        )
        self.addAsyncCleanup(self.client.aclose)

    async def upload(self, data, mime="image/png"):
        return await self.client.post("/photo", files={"image": ("skin", data, mime)})

    async def test_jpeg_and_png_show_three_candidates_and_preview(self):
        for format, mime in [("JPEG", "image/jpeg"), ("PNG", "image/png")]:
            with self.subTest(format=format):
                response = await self.upload(image_bytes(format), mime)
                self.assertEqual(response.status_code, 200)
                for label in ["여드름", "습진·접촉피부염", "정상 피부", "60.0%"]:
                    self.assertIn(label, response.text)
                self.assertIn("data:" + mime + ";base64,", response.text)
                self.assertIn("의학적 진단이 아닙니다", response.text)

    async def test_candidates_link_to_symptom_search_except_normal(self):
        response = await self.upload(image_bytes())
        self.assertIn('href="/?q=%EC%97%AC%EB%93%9C%EB%A6%84&amp;by=symptom"', response.text)  # 여드름
        self.assertIn('href="/?q=%EC%8A%B5%EC%A7%84&amp;by=symptom"', response.text)  # 습진
        self.assertEqual(response.text.count(" 약 찾기</a>"), 2)
        self.assertIn("여드름 약 찾기", response.text)

    async def test_uncertainty_threshold(self):
        for probability, uncertain in [(0.49, True), (0.5, False)]:
            self.classify.return_value = [{"cls": "acne", "label": "여드름", "prob": probability}]
            response = await self.upload(image_bytes())
            self.assertEqual(response.status_code, 200)
            self.assertEqual("분류가 불확실합니다" in response.text, uncertain)

    async def test_preview_uses_decoded_format(self):
        response = await self.upload(image_bytes("JPEG"), "image/png")
        self.assertEqual(response.status_code, 200)
        self.assertIn("data:image/jpeg;base64,", response.text)

    async def test_forged_content_type_rejects_gif_and_bmp(self):
        for format in ["GIF", "BMP"]:
            with self.subTest(format=format):
                response = await self.upload(image_bytes(format))
                self.assertEqual(response.status_code, 200)
                self.assertIn("JPEG 또는 PNG 사진만", response.text)
        self.classify.assert_not_called()

    async def test_broken_and_oversized_pixel_images_show_error(self):
        for data in [b"not an image", oversized_pixel_png()]:
            with self.subTest(bytes=len(data)):
                response = await self.upload(data)
                self.assertEqual(response.status_code, 200)
                self.assertIn("사진 파일을 읽을 수 없습니다", response.text)
        self.classify.assert_not_called()

    async def test_missing_wrong_mime_and_oversized_uploads(self):
        response = await self.client.post("/photo")
        self.assertIn("사진을 선택해 주세요", response.text)
        response = await self.upload(image_bytes(), "application/octet-stream")
        self.assertIn("JPEG 또는 PNG 사진만", response.text)
        response = await self.upload(b"x" * (photo.MAX_UPLOAD_BYTES + 1))
        self.assertEqual(response.status_code, 200)
        self.assertIn("10MB 이하의 사진만", response.text)
        self.classify.assert_not_called()

    async def assert_other_route_responds_during(self, target_name, return_value):
        started, release = threading.Event(), threading.Event()

        def block(*args):
            started.set()
            if not release.wait(timeout=2):
                raise RuntimeError("event loop did not release the worker")
            return return_value

        with patch.object(photo, target_name, side_effect=block):
            request = asyncio.create_task(self.upload(image_bytes()))
            try:
                self.assertTrue(await asyncio.to_thread(started.wait, 2))
                response = await asyncio.wait_for(self.client.get("/"), timeout=1)
                self.assertEqual(response.status_code, 200)
                self.assertFalse(request.done(), "photo processing blocked other requests")
            finally:
                release.set()
                photo_response = await request
            self.assertEqual(photo_response.status_code, 200)

    async def test_other_route_responds_during_inference(self):
        await self.assert_other_route_responds_during("classify", self.classify.return_value)

    async def test_other_route_responds_during_model_download(self):
        await self.assert_other_route_responds_during("load_model", (object(), ["test"]))


class Classification(unittest.TestCase):
    def test_classify_returns_class_and_korean_label_in_probability_order(self):
        class Session:
            def get_inputs(self):
                return [type("Input", (), {"name": "image"})]

            def run(self, outputs, feeds):
                return [[[0.2, 0.7, 0.1]]]

        labels = [("acne", "여드름"), ("eczema_dermatitis", "습진"), ("normal", "정상 피부")]
        with patch.object(photo, "load_model", return_value=(Session(), labels)):
            results = photo.classify(Image.new("RGB", (32, 32)))
        self.assertEqual([(r["cls"], r["label"]) for r in results],
                         [("eczema_dermatitis", "습진"), ("acne", "여드름"), ("normal", "정상 피부")])


class ModelDownloads(unittest.TestCase):
    def test_concurrent_downloads_only_publish_complete_files(self):
        barrier = threading.Barrier(2)
        payload = b"complete model"

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self):
                barrier.wait(timeout=2)
                return payload

        published = []
        replace = Path.replace

        def record_replace(path, target):
            published.append(path.read_bytes())
            return replace(path, target)

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "model.onnx"
            with (
                patch.object(photo, "MODEL_DIR", root),
                patch.object(photo, "_last_download_failure", None),
                patch.object(photo.urllib.request, "urlopen", return_value=Response()),
                patch.object(Path, "replace", record_replace),
                ThreadPoolExecutor(max_workers=2) as pool,
            ):
                requests = [pool.submit(photo.download, "http://test", path) for _ in range(2)]
                for request in requests:
                    request.result(timeout=3)
                self.assertIsNone(photo._last_download_failure)
            self.assertEqual(published, [payload, payload])
            self.assertEqual(path.read_bytes(), payload)
            self.assertEqual(list(root.iterdir()), [path])

    def test_concurrent_model_loads_initialize_once(self):
        started, release = threading.Event(), threading.Event()
        session = object()

        def create_session(*args, **kwargs):
            started.set()
            if not release.wait(timeout=2):
                raise RuntimeError("model initialization timed out")
            return session

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            model_path, labels_path = root / "model.onnx", root / "labels.json"
            model_path.write_bytes(b"model")
            labels_path.write_text(json.dumps({"class_names": ["acne"], "korean": {"acne": "여드름"}}))
            with (
                patch.object(photo, "MODEL_PATH", model_path),
                patch.object(photo, "LABELS_PATH", labels_path),
                patch.object(photo, "_model", None),
                patch.object(photo, "download_model"),
                patch.object(photo.ort, "InferenceSession", side_effect=create_session) as initialize,
                ThreadPoolExecutor(max_workers=2) as pool,
            ):
                first = pool.submit(photo.load_model)
                try:
                    self.assertTrue(started.wait(timeout=1))
                    second = pool.submit(photo.load_model)
                finally:
                    release.set()
                self.assertIs(first.result(timeout=3), second.result(timeout=3))
                initialize.assert_called_once()

    def test_failed_download_cleans_partial_file_and_observes_retry_delay(self):
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self):
                raise OSError("download interrupted")

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with (
                patch.object(photo, "MODEL_DIR", root),
                patch.object(photo, "_last_download_failure", None),
                patch.object(photo.urllib.request, "urlopen", return_value=Response()) as fetch,
            ):
                photo.download("http://test", root / "model.onnx")
                photo.download("http://test", root / "model.onnx")
                fetch.assert_called_once()
                self.assertEqual(list(root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
