"""Runs the real API with a stand-in document reader, for browser end-to-end tests.

Never contacts Gemini and never needs a real key. Usage (from the backend folder):
    ENV=development GEMINI_API_KEY=fake-key-for-tests python -m tests.e2e_server
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uvicorn  # noqa: E402

from app.main import create_app  # noqa: E402
from app.services.demo import SAMPLE_ROWS  # noqa: E402
from app.services.extraction import DocumentExtraction  # noqa: E402


class StandInReader:
    def extract_document(self, data, mime_type):
        return DocumentExtraction.model_validate(SAMPLE_ROWS)

    def batch_translate(self, texts, language):
        return [f"[{language}] {t}" for t in texts]


if __name__ == "__main__":
    uvicorn.run(create_app(extractor=StandInReader()), host="127.0.0.1", port=int(os.environ.get("PORT", "8000")))
