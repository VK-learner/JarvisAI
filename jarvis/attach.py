"""Files sent with a message (+ > Image / File): pictures and PDFs go to Claude as they are; text files
are put into the prompt. Anything else is refused with a plain reason."""
import base64
import binascii
from dataclasses import dataclass

IMAGE_TYPES = {"image/png", "image/jpeg", "image/gif", "image/webp"}
MAX_IMAGE = 5 * 1024 * 1024        # Claude's limit per picture (the page shrinks big photos first)
MAX_PDF = 20 * 1024 * 1024
MAX_TEXT = 2 * 1024 * 1024
MAX_TEXT_CHARS = 150_000           # characters of one text file put into the prompt
PER_MESSAGE = 6


class AttachError(Exception):
    pass


@dataclass(frozen=True)
class Item:
    name: str
    kind: str          # "image", "pdf" or "text"
    media_type: str
    data: str          # base64 (image, pdf) or the text itself

    @property
    def media(self) -> bool:
        return self.kind in ("image", "pdf")


def load(name: str, media_type: str, data_b64: str) -> Item:
    name = (name or "file").replace("\n", " ")[:120]
    try:
        raw = base64.b64decode(data_b64, validate=True)
    except (binascii.Error, ValueError):
        raise AttachError(f"{name}: the upload was damaged, please attach it again")
    media_type = (media_type or "").lower()
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        media_type = "image/png"
    elif raw[:3] == b"\xff\xd8\xff":
        media_type = "image/jpeg"
    elif raw[:6] in (b"GIF87a", b"GIF89a"):
        media_type = "image/gif"
    elif raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        media_type = "image/webp"
    elif raw[:5] == b"%PDF-":
        media_type = "application/pdf"
    if media_type in IMAGE_TYPES:
        if len(raw) > MAX_IMAGE:
            raise AttachError(f"{name} is too big (pictures up to 5 MB)")
        return Item(name, "image", media_type, base64.b64encode(raw).decode())
    if media_type == "application/pdf":
        if len(raw) > MAX_PDF:
            raise AttachError(f"{name} is too big (PDFs up to 20 MB)")
        return Item(name, "pdf", media_type, base64.b64encode(raw).decode())
    if media_type.startswith("image/"):
        raise AttachError(f"{name}: JARVIS can read PNG, JPEG, GIF and WebP pictures")
    if len(raw) > MAX_TEXT:
        raise AttachError(f"{name} is too big (text files up to 2 MB)")
    if b"\0" in raw[:8192]:
        raise AttachError(f"{name}: JARVIS can read pictures, PDFs and text files (code, logs, notes, CSV...)")
    text = raw.decode("utf-8", errors="replace")
    if len(text) > MAX_TEXT_CHARS:
        text = text[:MAX_TEXT_CHARS] + "\n[...file cut off here]"
    return Item(name, "text", "text/plain", text)


def as_text(item: Item) -> str:
    """How an attachment appears inside the transcript."""
    if item.kind == "text":
        return f"[Attached file {item.name}]\n<<<\n{item.data}\n>>>"
    return f"[Attached {'picture' if item.kind == 'image' else 'PDF'} {item.name}]"


def block(item: Item) -> dict:
    """Claude content block for a picture or PDF."""
    kind = "image" if item.kind == "image" else "document"
    return {"type": kind, "source": {"type": "base64", "media_type": item.media_type, "data": item.data}}
