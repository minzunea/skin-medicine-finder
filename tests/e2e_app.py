"""E2E server with deterministic photo inference; never used by the app server."""
from app.features import photo
from app.main import app

photo.load_model = lambda: (object(), [])
photo.classify = lambda image: [{"cls": "acne", "label": "여드름", "prob": 0.8}]
