"""The private runtime prompt and references, loaded only from AMW_VISION_DIR (never shipped in this repository)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

ENV = "AMW_VISION_DIR"
PROMPT = "system_ew_v2.6.md"        # owner 10 Dec: v2.5 + decision.trigger_level (the watched 5m close); v2.5: strong zones (no base inside a running correction) + GIFT fallback
REFS = Path("references")
_VERSION = re.compile(r"prompt_version:\s*([\w.-]+)")
_REF_ROW = re.compile(r"^\|\s*(R\d+)\s*\|\s*([^|]+?\.(?:png|jpe?g|webp))\s*\|", re.IGNORECASE | re.MULTILINE)
MEDIA = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


class Unavailable(RuntimeError):
    """The vision files are missing: the read is not made (one-line note to the owner)."""


@dataclass(frozen=True)
class Reference:
    name: str            # "R1"
    filename: str
    data: bytes
    media_type: str


@dataclass(frozen=True)
class VisionFiles:
    prompt: str          # system prompt text without the leading version comment
    version: str
    references: tuple[Reference, ...]


def folder(path: str | os.PathLike | None = None) -> Path:
    raw = path if path is not None else os.environ.get(ENV, "")
    if not raw:
        raise Unavailable(f"{ENV} is not set")
    p = Path(raw)
    if not p.is_dir():
        raise Unavailable(f"{ENV} folder not found")
    return p


def load(path: str | os.PathLike | None = None, prompt: str = PROMPT) -> VisionFiles:
    base = folder(path)
    prompt_file = base / "prompts" / prompt
    if not prompt_file.is_file():
        raise Unavailable("runtime prompt not found")
    text = prompt_file.read_text(encoding="utf-8")
    m = _VERSION.search(text.split("\n", 1)[0])
    if not m:
        raise Unavailable("runtime prompt has no version line")
    body = re.sub(r"^<!--.*?-->\s*", "", text, flags=re.DOTALL)
    readme = base / REFS / "README.md"
    if not readme.is_file():
        raise Unavailable("references README not found")
    refs = []
    for name, filename in _REF_ROW.findall(readme.read_text(encoding="utf-8")):
        f = base / REFS / filename.strip()
        media = MEDIA.get(f.suffix.lower())
        if not f.is_file() or media is None:
            raise Unavailable(f"reference {name} not found")
        refs.append(Reference(name, f.name, f.read_bytes(), media))
    if not refs:
        raise Unavailable("no references listed")
    return VisionFiles(body, m.group(1), tuple(sorted(refs, key=lambda r: int(r.name[1:]))))
