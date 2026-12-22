"""Entry point kept compatible with the original project:

    uvicorn main:app --reload      (from the backend/ folder)
    python main.py
"""
import logging

import uvicorn

from app.main import app  # noqa: F401  (exposed for uvicorn)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

if __name__ == "__main__":
    # Bound to localhost on purpose. Put a reverse proxy with HTTPS in front to expose it.
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
