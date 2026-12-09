"""The model request: system prompt + references as one cached prefix, then the charts and tables (not cached).
The client is always the caller's; no key is read here."""
from __future__ import annotations

import base64
import json
import re
import time

from .files import VisionFiles

FALLBACK_BETA = "server-side-fallback-2026-07-01"


def image(data: bytes, media_type: str) -> dict:
    return {"type": "image", "source": {"type": "base64", "media_type": media_type,
                                        "data": base64.standard_b64encode(bytes(data)).decode("ascii")}}


def content(files: VisionFiles, instrument: str, charts: list[tuple[str, bytes]], tables: list[str], *,
            trading_tf: str, rsi_period: int | None, inputs: list[str] | None = None,
            extra: list[dict] | None = None, examples: list[dict] | None = None) -> list[dict]:
    """`extra` (vision live): ready content blocks after the data inputs - the mode, plan, owner correction text and his
    "Owner chart" image, corrections history, typical move. `examples` (owner VL-Q25): the owner's chart examples
    ({"image", "media_type"}), right after the references, inside the cached prefix."""
    out: list[dict] = []
    for ref in files.references:
        out.append({"type": "text", "text": f"Reference {ref.name} (style only)"})
        out.append(image(ref.data, ref.media_type))
    for n, ex in enumerate(examples or [], 1):
        out.append({"type": "text", "text": f"Owner chart example {n} (a reference, never a rule)"})
        out.append(image(ex["image"], ex.get("media_type") or "image/jpeg"))
    if out:
        out[-1]["cache_control"] = {"type": "ephemeral"}       # system + references (+ examples) = the cached prefix
    for n, (tf, png) in enumerate(charts, start=1):
        out.append({"type": "text", "text": f"Image {n}: {instrument} {tf}"})
        out.append(image(png, "image/png"))
    out.append({"type": "text", "text": "\n\n".join(tables)})
    for block in inputs or []:                                # order 15: chain, settings, horizon, track record (data)
        out.append({"type": "text", "text": block})
    out.extend(extra or [])
    rsi = (f"The owner's RSI period is {rsi_period}; the RSI column is in the tables." if rsi_period
           else "The owner's RSI setting was not available: report divergence as \"not checked\".")
    shown = ", ".join(tf for tf, _ in charts)
    out.append({"type": "text", "text": f"Instrument: {instrument}. Timeframes shown (highest first): {shown}. "
                                        f"Trading timeframe: {trading_tf}. {rsi} Return only the JSON of section 11."})
    return out


def build(files: VisionFiles, user_content: list[dict], *, model: str, effort: str, max_tokens: int) -> dict:
    return {
        "model": model,
        "max_tokens": max_tokens,
        "system": [{"type": "text", "text": files.prompt}],
        "messages": [{"role": "user", "content": user_content}],
        "thinking": {"type": "adaptive"},
        "output_config": {"effort": effort},
        "betas": [FALLBACK_BETA],
        "fallbacks": "default",
    }


def usage_of(message) -> dict:
    u = getattr(message, "usage", None)

    def g(k):
        return int(getattr(u, k, 0) or 0) if u is not None else 0

    return {"input_tokens": g("input_tokens"), "output_tokens": g("output_tokens"),
            "cache_read": g("cache_read_input_tokens"), "cache_write": g("cache_creation_input_tokens")}


def text_of(message) -> str:
    return "".join(b.text for b in message.content if getattr(b, "type", "") == "text")


_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.DOTALL)


def parse_json(text: str):
    s = _FENCE.sub("", text.strip())
    try:
        return json.loads(s), None
    except json.JSONDecodeError as e:
        a, b = s.find("{"), s.rfind("}")
        if a >= 0 and b > a:
            try:
                return json.loads(s[a:b + 1]), None
            except json.JSONDecodeError:
                pass
        return None, f"not valid JSON: {e.msg} at character {e.pos}"


def call(client, req: dict):
    """One streamed request; returns (message, seconds)."""
    t0 = time.monotonic()
    with client.beta.messages.stream(**req) as stream:
        msg = stream.get_final_message()
    return msg, time.monotonic() - t0


def retry_request(req: dict, first, error: str) -> dict:
    """The same request plus the model's first answer and the error text (one retry only)."""
    msgs = list(req["messages"]) + [
        {"role": "assistant", "content": first.content},
        {"role": "user", "content": [{"type": "text", "text": f"Your output could not be used: {error}. "
                                                              "Return only the corrected JSON of section 11."}]},
    ]
    return {**req, "messages": msgs}
