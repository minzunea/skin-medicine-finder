import asyncio
import base64
import http.client
import io
import json
import re
import struct
import tempfile
import threading
import unittest
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote

import httpx
from PIL import Image

from app.features import photo
from app.main import app


def image_bytes(format="PNG"):
    data = io.BytesIO()
    Image.new("RGB", (32, 32), (200, 100, 100)).save(data, format=format)
    return data.getvalue()


def mpo_bytes():
    data = io.BytesIO()
    first, second = Image.new("RGB", (32, 32), "red"), Image.new("RGB", (32, 32), "blue")
    first.save(data, format="MPO", save_all=True, append_images=[second])
    return data.getvalue()


def oversized_pixel_png(width=20000, height=10000):
    def chunk(kind, data):
        checksum = zlib.crc32(kind + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", checksum)

    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(b""))
        + chunk(b"IEND", b"")
    )


class PhotoRequests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        photo._drug_cache.clear()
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

    async def test_jpeg_and_png_show_top_candidate_and_preview(self):
        for format, mime in [("JPEG", "image/jpeg"), ("PNG", "image/png")]:
            with self.subTest(format=format):
                response = await self.upload(image_bytes(format), mime)
                self.assertEqual(response.status_code, 200)
                for label in ["여드름", "60.0%"]:
                    self.assertIn(label, response.text)
                self.assertIn("data:image/jpeg;base64,", response.text)  # 미리보기는 항상 JPEG 축소본
                self.assertIn("의학적 진단이 아닙니다", response.text)

    async def test_uncertainty_threshold(self):
        for probability, uncertain in [(0.49, True), (0.5, False)]:
            self.classify.return_value = [{"cls": "acne", "label": "여드름", "prob": probability}]
            response = await self.upload(image_bytes())
            self.assertEqual(response.status_code, 200)
            self.assertEqual("증상을 특정하지 못했습니다" in response.text, uncertain)

    async def test_uncertain_result_shows_candidates_and_advises_visit(self):
        self.classify.return_value = [
            {"label": "여드름", "prob": 0.4},
            {"label": "습진·접촉피부염", "prob": 0.35},
        ]
        response = await self.upload(image_bytes())
        self.assertIn("습진·접촉피부염", response.text)
        self.assertIn("35.0%", response.text)
        self.assertIn("병원에서 진료", response.text)
        self.assertIn("data:image/jpeg;base64,", response.text)

    async def test_photo_result_links_selected_medicine_to_existing_search(self):
        self.classify.return_value = [{"cls": "acne", "label": "여드름", "prob": 0.8}]
        with patch.object(photo.search, "api_key", return_value="test"), patch.object(
            photo.search, "request_items", return_value=([{"itemSeq": "123", "itemName": "제품"}], 1)
        ):
            response = await self.upload(image_bytes())
        self.assertIn('href="/?item_seq=123"', response.text)
        self.assertIn('aria-label="제품 선택"', response.text)

    async def test_uncertain_result_does_not_search_for_drugs(self):
        self.classify.return_value = [{"cls": "acne", "label": "여드름", "prob": 0.3}]
        with patch.object(photo, "related_drugs") as lookup:
            await self.upload(image_bytes())
        lookup.assert_not_called()

    async def test_insect_bite_uses_specific_term_and_shows_efficacy_and_source(self):
        self.classify.return_value = [{"cls": "insect_bite", "label": "벌레 물림", "prob": 0.85}]
        long_efficacy = "이 약은 습진, 피부염, 땀띠, 옻 등에 의한 피부염, 가려움, 벌레물린데, 두드러기에 사용합니다. " + ("안내 " * 30)
        with patch.object(photo.search, "api_key", return_value="test"), patch.object(
            photo.search,
            "request_items",
            return_value=([{"itemSeq": "199201236", "itemName": "물린디액", "entpName": "신신제약(주)", "efcyQesitm": long_efficacy}], 67),
        ) as request:
            response = await self.upload(image_bytes())
        self.assertEqual(unquote(request.call_args[0][0]), "efcyQesitm=벌레물린데")
        self.assertIn("표시 순서는 추천 순위가 아니며", response.text)
        self.assertIn("출처: 식품의약품안전처 e약은요", response.text)
        self.assertIn("이 약은 습진, 피부염", response.text)
        self.assertIn("…", response.text)

    async def test_photo_drugs_distinguishes_empty_and_error_states(self):
        with patch.object(photo.search, "api_key", return_value="test"), patch.object(
            photo.search, "request_items", return_value=([], 0)
        ):
            empty_response = await self.client.get("/photo/drugs?label=insect_bite&page=1")
        self.assertEqual(empty_response.status_code, 200)
        self.assertIn("관련 약 검색 결과가 없습니다.", empty_response.text)
        self.assertNotIn('role="alert"', empty_response.text)

        photo._drug_cache.clear()
        with patch.object(photo.search, "api_key", return_value="test"), patch.object(
            photo.search, "request_items", side_effect=httpx.ConnectError("boom")
        ):
            error_response = await self.client.get("/photo/drugs?label=insect_bite&page=1")
        self.assertEqual(error_response.status_code, 200)
        self.assertIn('role="alert"', error_response.text)
        self.assertIn("약 정보를 불러오지 못했습니다.", error_response.text)

    async def test_normal_skin_result_skips_drug_search(self):
        self.classify.return_value = [{"cls": "normal", "label": "정상 피부", "prob": 0.9}]
        with patch.object(photo.search, "request_items") as request:
            response = await self.upload(image_bytes())
        request.assert_not_called()
        self.assertIn("이 분류 결과에 연결된 약 검색이 없습니다.", response.text)

    async def test_photo_drug_pagination_uses_same_cards_across_api_pages(self):
        def api(*args, page=1):
            return ([{"itemSeq": str(i), "itemName": f"제품{i}"}
                     for i in range((page - 1) * 30, page * 30)], 60)
        with patch.object(photo.search, "api_key", return_value="test"), patch.object(
            photo.search, "request_items", side_effect=api
        ):
            sixth = await self.client.get("/photo/drugs?label=acne&page=6")
            seventh = await self.client.get("/photo/drugs?label=acne&page=7")
        self.assertIn("제품25", sixth.text)
        self.assertIn("제품30", seventh.text)
        self.assertIn('aria-label="제품30 선택"', seventh.text)
        self.assertIn('page=8', seventh.text)
        self.assertNotIn("제품25", seventh.text)

    async def test_adjacent_photo_pages_reuse_api_response(self):
        items = [{"itemSeq": str(i), "itemName": f"제품{i}"} for i in range(30)]
        with patch.object(photo.search, "api_key", return_value="test"), patch.object(
            photo.search, "request_items", return_value=(items, 40)
        ) as request:
            first = await self.client.get("/photo/drugs?label=acne&page=1")
            second = await self.client.get("/photo/drugs?label=acne&page=2")
        self.assertIn("제품0", first.text)
        self.assertIn("제품5", second.text)
        request.assert_called_once()
        self.assertIn('aria-current="page"', second.text)

    async def test_slow_photo_search_does_not_block_other_search_terms(self):
        started, release = threading.Event(), threading.Event()

        def api(query, page=1):
            if "여드름" in unquote(query):
                started.set()
                if not release.wait(timeout=3):
                    raise RuntimeError("search was not released")
            return ([{"itemSeq": "123", "itemName": "제품"}], 1)

        with patch.object(photo.search, "api_key", return_value="test"), patch.object(
            photo.search, "request_items", side_effect=api
        ):
            first = asyncio.create_task(self.client.get("/photo/drugs?label=acne"))
            try:
                self.assertTrue(await asyncio.to_thread(started.wait, 2))
                second = await asyncio.wait_for(self.client.get("/photo/drugs?label=urticaria"), timeout=1)
                self.assertEqual(second.status_code, 200)
                self.assertIn("제품", second.text)
            finally:
                release.set()
                await first

    async def test_format_is_judged_by_content_not_content_type(self):
        # 진짜 JPEG인데 브라우저·앱이 꼬리표를 엉뚱하게 보내도 분류함
        for mime in ["image/png", "application/octet-stream"]:
            with self.subTest(mime=mime):
                response = await self.upload(image_bytes("JPEG"), mime)
                self.assertIn("60.0%", response.text)

    async def test_large_jpeg_is_decoded_smaller_and_preview_is_thumbnail(self):
        data = io.BytesIO()
        Image.new("RGB", (4000, 3000), (200, 100, 100)).save(data, format="JPEG")
        response = await self.upload(data.getvalue(), "image/jpeg")
        self.assertIn("60.0%", response.text)
        decoded = self.classify.call_args[0][0]
        self.assertEqual(decoded.size, (2000, 1500))  # 1/2로 풀림: 1024px 이상 남기는 가장 작은 크기
        preview = re.search(r'data:image/jpeg;base64,([^"]+)', response.text).group(1)
        self.assertEqual(Image.open(io.BytesIO(base64.b64decode(preview))).size, (640, 480))

    async def test_preview_applies_exif_rotation_but_model_input_does_not(self):
        # 휴대폰 세로 사진: 가로로 저장하고 EXIF Orientation=6(시계 방향 90도 회전)으로 표시
        exif = Image.Exif()
        exif[0x0112] = 6
        data = io.BytesIO()
        Image.new("RGB", (400, 200), (200, 100, 100)).save(data, format="JPEG", exif=exif)
        response = await self.upload(data.getvalue(), "image/jpeg")
        preview = re.search(r'data:image/jpeg;base64,([^"]+)', response.text).group(1)
        self.assertEqual(Image.open(io.BytesIO(base64.b64decode(preview))).size, (200, 400))
        self.assertEqual(self.classify.call_args[0][0].size, (400, 200))  # 학습 때처럼 회전 없이

    async def test_forged_content_type_rejects_gif_and_bmp(self):
        for format in ["GIF", "BMP"]:
            with self.subTest(format=format):
                response = await self.upload(image_bytes(format))
                self.assertEqual(response.status_code, 200)
                self.assertIn("JPEG 또는 PNG 사진만", response.text)
        self.classify.assert_not_called()

    async def test_broken_image_shows_error(self):
        response = await self.upload(b"not an image")
        self.assertEqual(response.status_code, 200)
        self.assertIn("사진 파일을 읽을 수 없습니다", response.text)
        self.classify.assert_not_called()

    async def test_multi_picture_jpeg_is_accepted(self):
        response = await self.upload(mpo_bytes(), "image/jpeg")
        self.assertIn("60.0%", response.text)
        self.assertIn("data:image/jpeg;base64,", response.text)

    async def test_png_with_too_many_pixels_rejected_before_decoding(self):
        # 파일은 몇 바이트지만 풀면 수백 MB: 6400만, 2억 화소
        for width, height in [(8000, 8000), (20000, 10000)]:
            with self.subTest(pixels=width * height):
                response = await self.upload(oversized_pixel_png(width, height))
                self.assertIn("PNG 사진의 해상도가 너무 큽니다", response.text)
        self.classify.assert_not_called()

    async def test_label_mismatch_and_missing_model_show_one_notice(self):
        self.classify.side_effect = ValueError("mismatch")
        response = await self.upload(image_bytes())
        self.assertIn("모델과 labels.json이 맞지 않습니다", response.text)
        with patch.object(photo, "load_model", return_value=None):
            response = await self.upload(image_bytes())
        self.assertEqual(response.text.count("분류 모델을 내려받지 못했습니다"), 1)

    async def test_missing_and_oversized_uploads(self):
        response = await self.client.post("/photo")
        self.assertIn("사진을 선택해 주세요", response.text)
        response = await self.upload(b"x" * (photo.MAX_UPLOAD_BYTES + 1))
        self.assertEqual(response.status_code, 200)
        self.assertIn("50MB 이하의 사진만", response.text)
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

        labels = [{"cls": "acne", "label": "여드름"}, {"cls": "eczema_dermatitis", "label": "습진"}, {"cls": "normal", "label": "정상 피부"}]
        with patch.object(photo, "load_model", return_value=(Session(), labels)):
            results = photo.classify(Image.new("RGB", (32, 32)))
        self.assertEqual([(r["cls"], r["label"]) for r in results],
                         [("eczema_dermatitis", "습진"), ("acne", "여드름"), ("normal", "정상 피부")])


class ModelDownloads(unittest.TestCase):
    def test_classification_preserves_model_label_id_after_sorting(self):
        class Session:
            def get_inputs(self):
                return [type("Input", (), {"name": "image"})()]

            def run(self, *_args):
                return [[[0.1, 0.8, 0.1]]]

        labels = [
            {"cls": "acne", "label": "여드름"},
            {"cls": "insect_bite", "label": "벌레 물림"},
            {"cls": "normal", "label": "정상 피부"},
        ]
        with patch.object(photo, "load_model", return_value=(Session(), labels)):
            result = photo.classify(Image.new("RGB", (8, 8)))
        self.assertEqual(result[0]["cls"], "insect_bite")
        self.assertEqual(result[0]["label"], "벌레 물림")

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
        # IncompleteRead: 서버가 약속한 길이보다 일찍 연결을 닫음 (OSError가 아님)
        for error in [OSError("download interrupted"), http.client.IncompleteRead(b"partial", 100)]:
            class Response:
                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    pass

                def read(self):
                    raise error

            with self.subTest(error=type(error).__name__), tempfile.TemporaryDirectory() as directory:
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

    def test_replace_refused_after_other_download_published_is_not_failure(self):
        # Windows: 다른 요청이 먼저 완성본을 올린 직후 같은 경로로의 replace가 권한 오류로 거부됨
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def read(self):
                return b"complete model"

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "model.onnx"

            def refuse_replace(tmp, target):
                Path(target).write_bytes(b"complete model")  # 다른 요청이 먼저 공개함
                raise PermissionError("access denied")

            with (
                patch.object(photo, "MODEL_DIR", root),
                patch.object(photo, "_last_download_failure", None),
                patch.object(photo.urllib.request, "urlopen", return_value=Response()),
                patch.object(Path, "replace", refuse_replace),
            ):
                photo.download("http://test", path)
                self.assertIsNone(photo._last_download_failure)
            self.assertEqual(list(root.iterdir()), [path])


class Preprocessing(unittest.TestCase):
    def test_classify_feeds_training_shaped_input(self):
        fed = {}

        class Session:
            def get_inputs(self):
                return [type("Input", (), {"name": "image"})]

            def run(self, outputs, feeds):
                fed.update(feeds)
                return [[[0.2, 0.7, 0.1]]]

        labels = [{"cls": "acne", "label": "여드름"}, {"cls": "eczema_dermatitis", "label": "습진"},
                  {"cls": "urticaria", "label": "두드러기"}]
        with patch.object(photo, "load_model", return_value=(Session(), labels)):
            photo.classify(Image.new("RGB", (500, 300), (255, 0, 0)))
        batch = fed["image"]
        # 학습과 같은 입력: (1, 224, 224, 3) float32, 0~255 그대로(정규화하지 않음)
        self.assertEqual((batch.shape, str(batch.dtype)), ((1, 224, 224, 3), "float32"))
        self.assertEqual(float(batch.max()), 255.0)


if __name__ == "__main__":
    unittest.main()
