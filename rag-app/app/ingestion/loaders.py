"""Multimodal document loaders for text, PDF, and image payloads."""

from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageStat
from pypdf import PdfReader

TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".csv", ".json", ".log", ".yaml", ".yml"}
PDF_EXTENSIONS = {".pdf"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}


@dataclass
class LoadedDocument:
    """Normalized representation of an ingested file."""

    source: str
    modality: str
    text: str
    image_bytes: bytes | None = None
    image_mime: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def extract_image_metadata(raw_bytes: bytes, filename: str) -> tuple[str, dict[str, Any]]:
    """Inspect image bytes with Pillow and return a descriptive summary plus metadata."""
    with Image.open(BytesIO(raw_bytes)) as img:
        width, height = img.size
        img_format = (img.format or Path(filename).suffix.lstrip(".") or "PNG").upper()
        rgb = img.convert("RGB")
        stat = ImageStat.Stat(rgb)
        r_mean, g_mean, b_mean = (round(v, 1) for v in stat.mean[:3])
        brightness = round((0.299 * r_mean + 0.587 * g_mean + 0.114 * b_mean) / 255.0, 2)

    mime_map = {
        "JPG": "image/jpeg",
        "JPEG": "image/jpeg",
        "PNG": "image/png",
        "WEBP": "image/webp",
        "BMP": "image/bmp",
        "GIF": "image/gif",
    }
    mime_type = mime_map.get(img_format, "image/png")
    summary = (
        f"Image file '{filename}' ({img_format}, {width}x{height}px, "
        f"avg_rgb=({r_mean}, {g_mean}, {b_mean}), brightness={brightness})."
    )
    meta = {
        "width": width,
        "height": height,
        "format": img_format,
        "mime_type": mime_type,
        "brightness": brightness,
    }
    return summary, meta


def load_file_bytes(filename: str, raw_bytes: bytes, caption: str | None = None) -> LoadedDocument:
    """Parse uploaded bytes into a LoadedDocument based on file extension."""
    ext = Path(filename).suffix.lower()

    if ext in TEXT_EXTENSIONS:
        decoded = raw_bytes.decode("utf-8", errors="replace").strip()
        if not decoded:
            raise ValueError(f"Uploaded text file '{filename}' is empty.")
        return LoadedDocument(
            source=filename,
            modality="text",
            text=decoded,
            metadata={"extension": ext, "bytes": len(raw_bytes)},
        )

    if ext in PDF_EXTENSIONS:
        reader = PdfReader(BytesIO(raw_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        joined = "\n".join(p.strip() for p in pages if p.strip())
        if not joined:
            raise ValueError(f"No extractable text found in PDF '{filename}'.")
        return LoadedDocument(
            source=filename,
            modality="pdf",
            text=joined,
            metadata={"extension": ext, "page_count": len(reader.pages)},
        )

    if ext in IMAGE_EXTENSIONS:
        summary, meta = extract_image_metadata(raw_bytes, filename)
        parts = [summary]
        if caption and caption.strip():
            parts.append(f"User caption: {caption.strip()}")
            meta["user_caption"] = caption.strip()
        return LoadedDocument(
            source=filename,
            modality="image",
            text=" ".join(parts),
            image_bytes=raw_bytes,
            image_mime=meta["mime_type"],
            metadata=meta,
        )

    raise ValueError(
        f"Unsupported file extension '{ext}'. "
        f"Supported: {sorted(TEXT_EXTENSIONS | PDF_EXTENSIONS | IMAGE_EXTENSIONS)}"
    )
