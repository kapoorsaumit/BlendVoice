"""Vision-model adapters. DeepSeek V4.1 Flash is the default; the base class
only needs an OpenAI-compatible /chat/completions streaming endpoint, so a
different vision model can be dropped in without touching the agent loop."""

from __future__ import annotations

import asyncio
import json
import re
import time
from dataclasses import dataclass, field
from typing import AsyncIterator
from urllib.parse import urlsplit

import httpx

from .config import Config
from .logs import get_logger
from .pricing import cost_from_usage, PriceModel, DEEPSEEK_FLASH, TOKENHARBOR_FLASH, TOKENHARBOR_FREE, Cost


class ModelError(RuntimeError):
    def __init__(self, message: str, status: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status = status
        self.retryable = retryable


@dataclass
class RequestStats:
    started_at: float = field(default_factory=time.monotonic)
    headers_at: float | None = None
    first_token_at: float | None = None
    finished_at: float | None = None
    usage: dict = field(default_factory=dict)
    finish_reason: str | None = None


def data_url(jpeg: bytes) -> str:
    import base64

    return "data:image/jpeg;base64," + base64.b64encode(jpeg).decode("ascii")


def user_content(text: str, images: list[bytes] | None = None, detail: str = "high") -> list[dict]:
    parts: list[dict] = [{"type": "text", "text": text}]
    for jpeg in images or []:
        parts.append({"type": "image_url", "image_url": {"url": data_url(jpeg), "detail": detail}})
    return parts


def _sanitize(text: str, key: str | None) -> str:
    if key:
        text = text.replace(key, "[redacted]")
    return " ".join(text.split())[:400]


def friendly_http_error(status: int, raw: str, model: str) -> tuple[str, bool]:
    """Turn a gateway HTTP error into a short actionable message + retryable flag.

    Token Harbor 429 (free allowance used up) and 402 (no plan / wallet) are not
    worth retrying in 1 second; explain the fix (reset time, top-up, or an
    optional BLENDVOICE_FALLBACK_MODEL)."""
    low = (raw or "").lower()
    if status == 429 and "allowance" in low:
        m = re.search(r"next rolling 7-day period starts on ([^.\n]+)", raw or "", re.I)
        when = f" It resets on {m.group(1).strip()}." if m else ""
        return (
            f"Token Harbor: the free allowance for {model} is used up (HTTP 429).{when} "
            "Wait for the reset, top up, or set BLENDVOICE_FALLBACK_MODEL (for example deepseek-v4.1-flash) to switch models automatically.",
            False,
        )
    if status == 402:
        return (
            f"Token Harbor: {model} needs wallet balance or an active plan (HTTP 402). "
            "Top up at tokenharbor.ai/dashboard, use the free model (deepseek-flash), or start a Pass on the account that owns this key.",
            False,
        )
    if status == 401:
        return (
            "Model API rejected the API key (HTTP 401). Check the key value. A Token Harbor key "
            "(starts with thk_) only works on https://tokenharbor.ai, never on api.deepseek.com; "
            "when no base URL is set, thk_ keys are now routed to Token Harbor automatically "
            "(or pass BLENDVOICE_BASE_URL=https://tokenharbor.ai).",
            False,
        )
    retry = status in (429, 500, 502, 503, 504)
    return f"Model API HTTP {status}: {raw}", retry


class VisionAdapter:
    """OpenAI-compatible streaming chat adapter with image content blocks."""

    supports_images = True
    native_deepseek = False
    price: PriceModel = DEEPSEEK_FLASH

    def __init__(self, model: str, api_key: str | None, base_url: str, timeout_s: float = 90.0):
        self.model = model
        self._key = api_key
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        self.name = f"{self.vendor}:{model}"
        self.last_usage: dict = {}
        self.last_stats = RequestStats()
        self._client: httpx.AsyncClient | None = None

    @property
    def vendor(self) -> str:
        return "deepseek" if "deepseek" in self.base_url else "openai-compatible"

    def headers(self) -> dict[str, str]:
        h = {"content-type": "application/json", "accept": "text/event-stream"}
        if self._key:
            h["authorization"] = f"Bearer {self._key}"
        return h

    def payload(self, messages: list[dict], max_tokens: int) -> dict:
        p = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "max_tokens": int(max_tokens),
            "temperature": 0.1,
            "stream_options": {"include_usage": True},
        }
        if getattr(self, "thinking_off", False):
            # Gateways that pass through DeepSeek's thinking switch: without it the
            # free model can spend the whole reply budget on hidden reasoning and
            # return empty content (verified on Token Harbor's deepseek-v4.1-flash:free).
            p["thinking"] = {"type": "disabled"}
        return p

    def endpoint(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return self.base_url + "/chat/completions"

    async def stream(self, messages: list[dict], max_tokens: int = 700, cancel_event: asyncio.Event | None = None) -> AsyncIterator[str]:
        if not self._key:
            raise ModelError("No API key. Set DEEPSEEK_API_KEY or BLENDVOICE_API_KEY in the environment (never in the repo).")
        self.last_usage = {}
        stats = self.last_stats = RequestStats()
        payload = self.payload(messages, max_tokens)
        log = get_logger()
        log.debug("model request start model=%s messages=%d max_tokens=%d", self.model, len(messages), max_tokens)
        timeout = httpx.Timeout(connect=10.0, read=self.timeout_s, write=30.0, pool=10.0)
        client = self._client
        if client is None or getattr(client, "is_closed", False):
            client = httpx.AsyncClient(timeout=timeout)
            self._client = client
        try:
            async with client.stream("POST", self.endpoint(), headers=self.headers(), json=payload) as resp:
                stats.headers_at = time.monotonic()
                if resp.status_code >= 400:
                    body = (await resp.aread()).decode("utf-8", "replace")
                    msg = body
                    try:
                        obj = json.loads(body)
                        msg = (obj.get("error") or {}).get("message") or body
                    except Exception:
                        pass
                    clean = _sanitize(str(msg), self._key)
                    log.warning("model HTTP %s: %s", resp.status_code, clean)
                    friendly, retry = friendly_http_error(resp.status_code, clean, self.model)
                    raise ModelError(friendly, status=resp.status_code, retryable=retry)
                async for line in resp.aiter_lines():
                    if cancel_event is not None and cancel_event.is_set():
                        raise asyncio.CancelledError()
                    if not line:
                        continue
                    line = line.strip()
                    if not line.startswith("data:"):
                        continue
                    data = line[5:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        ev = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(ev, dict) and ev.get("error"):
                        err = ev["error"]
                        msg = err.get("message", "") if isinstance(err, dict) else str(err)
                        raise ModelError(f"DeepSeek stream error: {_sanitize(str(msg), self._key)}", retryable=True)
                    if isinstance(ev, dict) and ev.get("usage"):
                        self.last_usage = ev["usage"]
                    for choice in ev.get("choices") or [] if isinstance(ev, dict) else []:
                        delta = choice.get("delta") or {}
                        text = delta.get("content")
                        if text:
                            if stats.first_token_at is None:
                                stats.first_token_at = time.monotonic()
                            yield text
                        if choice.get("finish_reason"):
                            stats.finish_reason = choice.get("finish_reason")
            stats.finished_at = time.monotonic()
            self.last_usage = dict(self.last_usage or {})
            stats.usage = dict(self.last_usage)
            log.info(
                "model stream done model=%s tokens=%s completion=%s finish=%s",
                self.model,
                self.last_usage.get("total_tokens"),
                self.last_usage.get("completion_tokens"),
                stats.finish_reason,
            )
        except httpx.TimeoutException as exc:
            raise ModelError(f"Model request timed out ({type(exc).__name__}). Check the network and try again.", retryable=True) from None
        except httpx.HTTPError as exc:
            raise ModelError(f"Network error talking to the model: {_sanitize(str(exc), self._key)}", retryable=True) from None
        finally:
            # Keep the one AsyncClient open for the next turn (connection reuse);
            # aclose() closes it at the end of the run.
            pass

    async def aclose(self) -> None:
        if self._client is not None:
            try:
                await self._client.aclose()
            except Exception:
                pass
            self._client = None

    def cost(self, usage: dict | None = None, estimated_input_chars: int = 0, estimated_output_chars: int = 0) -> Cost:
        usage = usage if usage is not None else self.last_usage
        if usage:
            return cost_from_usage(usage, self.price)
        # No usage in response: estimate conservatively (cache-miss prompt).
        prompt = max(0, int(estimated_input_chars / 3.5)) + 1024 * 0
        completion = max(0, int(estimated_output_chars / 3.5))
        est_usage = {"prompt_tokens": prompt, "completion_tokens": completion, "prompt_cache_miss_tokens": prompt}
        c = cost_from_usage(est_usage, self.price)
        c.estimated = True
        return c


class DeepSeekAdapter(VisionAdapter):
    """DeepSeek ``deepseek-flash`` (served by DeepSeek-V4.1-Flash-1214 or later).

    Official Computer Use guide checked 2026-12-22. Thinking is disabled for
    latency; images use OpenAI-compatible image_url content blocks; the guide
    does not define click coordinates, so the BlendVoice prompt defines its own
    0..1000 grid over the supplied Blender window image. Freefall's DeepSeek
    adapter independently adopted the same 0..1000 convention.
    """

    native_deepseek = True

    def payload(self, messages: list[dict], max_tokens: int) -> dict:
        p = super().payload(messages, max_tokens)
        p["thinking"] = {"type": "disabled"}
        return p

    def endpoint(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return self.base_url + "/chat/completions"


class GenericVisionAdapter(VisionAdapter):
    """Any OpenAI-compatible vision model. Set BLENDVOICE_ADAPTER=generic,
    BLENDVOICE_MODEL, BLENDVOICE_BASE_URL and BLENDVOICE_API_KEY (or
    OPENAI_COMPATIBLE_API_KEY). Pricing/cap use DeepSeek rates unless replaced."""

    def endpoint(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return self.base_url + "/chat/completions"


def create_adapter(config: Config) -> VisionAdapter:
    """Build the adapter.

    DeepSeek host: the DeepSeek key is sent ONLY to api.deepseek.com. Token
    Harbor (openai-compatible router) uses BLENDVOICE_API_KEY and its own
    price model; the default model name deepseek-flash maps to the gateway id
    deepseek-v4.1-flash-1214 there.
    """
    import os

    adapter = (config.adapter or "deepseek").lower()
    base = config.base_url
    host = (urlsplit(base).hostname or "").lower()
    is_tokenharbor = host == "tokenharbor.ai" or host.endswith(".tokenharbor.ai")
    if is_tokenharbor and not base.rstrip("/").endswith("/v1"):
        base = base.rstrip("/") + "/v1"
    if adapter in ("generic", "openai-compatible"):
        key = (
            os.environ.get("OPENAI_COMPATIBLE_API_KEY")
            or os.environ.get("BLENDVOICE_API_KEY")
            or os.environ.get("DEEPSEEK_API_KEY")
            or ""
        )
        result: VisionAdapter = GenericVisionAdapter(config.model, key or None, base)
    elif host == "api.deepseek.com":
        key = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("BLENDVOICE_API_KEY")
        result = DeepSeekAdapter(config.model, key, base)
    else:
        # Token Harbor or another custom gateway: accept either key variable.
        key = os.environ.get("BLENDVOICE_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")
        result = DeepSeekAdapter(config.model, key, base)
    if config.session_key:
        if host != "tokenharbor.ai" or urlsplit(base).scheme != "https":
            raise ValueError("Session keys require https://tokenharbor.ai")
        result._key = config.session_key
    if is_tokenharbor:
        # Token Harbor catalog: deepseek-v4.1-flash:free runs on the account's
        # free allowance (0). The paid deepseek-v4.1-flash-1214 (and -fast /
        # -ultrafast) variants need wallet balance. An explicit BLENDVOICE_MODEL
        # is always kept as the user chose it.
        if config.model in ("deepseek-flash", ""):
            result.model = "deepseek-v4.1-flash:free"
        result.price = TOKENHARBOR_FREE if str(result.model).endswith(":free") else TOKENHARBOR_FLASH
        result.thinking_off = True  # verified: clean JSON, ~3.7s instead of empty 700-token replies
    return result
