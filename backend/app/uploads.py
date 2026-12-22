"""Upload validation. The browser-supplied Content-Type and file name are never
trusted: the type is decided from the file's own leading bytes."""
from __future__ import annotations

from fastapi import HTTPException, UploadFile


def sniff_mime(data: bytes) -> str | None:
    if data[:5] == b"%PDF-":
        return "application/pdf"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def read_upload(file: UploadFile, max_bytes: int) -> tuple[bytes, str]:
    data = file.file.read(max_bytes + 1)
    if not data:
        raise HTTPException(status_code=400, detail="The uploaded file is empty.")
    if len(data) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File is too large (limit {max_bytes // (1024 * 1024)} MB).")
    mime = sniff_mime(data)
    if mime is None:
        raise HTTPException(status_code=415, detail="Unsupported file. Upload a PDF, JPG, PNG or WEBP.")
    return data, mime
