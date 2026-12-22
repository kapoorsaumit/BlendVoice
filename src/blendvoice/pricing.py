"""DeepSeek V4.1 Flash pricing and daily spending cap.

Prices checked in the official docs on 2026-12-22:
https://api-docs.deepseek.com/quick_start/pricing
Model ``deepseek-flash`` is served by DeepSeek-V4.1-Flash-1214.

Per 1M tokens (USD):
  input cache hit   off-peak 0.003   peak 0.006
  input cache miss  off-peak 0.15    peak 0.30
  output            off-peak 0.60    peak 1.20
Peak: 01:00-04:00 and 06:00-10:00 UTC, Monday-Friday (Chinese public holidays
are not modelled and are conservatively billed at peak). Everything else is
off-peak. The model adapter is generic; supply another PriceModel for another
vision model.
"""

from __future__ import annotations

import datetime as _dt
import json
import os
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class PriceModel:
    name: str = "deepseek-flash"
    served_version: str = "DeepSeek-V4.1-Flash-1214"
    cache_hit_offpeak: float = 0.003
    cache_hit_peak: float = 0.006
    cache_miss_offpeak: float = 0.15
    cache_miss_peak: float = 0.30
    output_offpeak: float = 0.60
    output_peak: float = 1.20

    def is_peak(self, when: _dt.datetime | None = None) -> bool:
        when = when or _dt.datetime.now(_dt.timezone.utc)
        if when.tzinfo is None:
            when = when.replace(tzinfo=_dt.timezone.utc)
        utc = when.astimezone(_dt.timezone.utc)
        if utc.weekday() >= 5:
            return False
        hour = utc.hour + utc.minute / 60.0
        return (1.0 <= hour < 4.0) or (6.0 <= hour < 10.0)

    def rates(self, when: _dt.datetime | None = None) -> tuple[float, float, float]:
        peak = self.is_peak(when)
        return (
            self.cache_hit_peak if peak else self.cache_hit_offpeak,
            self.cache_miss_peak if peak else self.cache_miss_offpeak,
            self.output_peak if peak else self.output_offpeak,
        )


DEEPSEEK_FLASH = PriceModel()

# DeepSeek V4.1 Flash served through Token Harbor (openai-compatible gateway).
# Rates from the Token Harbor model page (2026-12): off-peak $0.075 in /
# $0.30 out, peak $0.15 in / $0.60 out, cache hit $0.0015 both windows.
TOKENHARBOR_FLASH = PriceModel(
    name="deepseek-v4.1-flash-1214",
    served_version="DeepSeek-V4.1-Flash-1214",
    cache_hit_offpeak=0.0015,
    cache_hit_peak=0.0015,
    cache_miss_offpeak=0.075,
    cache_miss_peak=0.15,
    output_offpeak=0.30,
    output_peak=0.60,
)

# Token Harbor free-tier variant of the same model: billed $0 against the
# account's free allowance, not against the wallet (so the cost line shows 0).
TOKENHARBOR_FREE = PriceModel(
    name="deepseek-v4.1-flash:free",
    served_version="DeepSeek-V4.1-Flash-1214",
    cache_hit_offpeak=0.0,
    cache_hit_peak=0.0,
    cache_miss_offpeak=0.0,
    cache_miss_peak=0.0,
    output_offpeak=0.0,
    output_peak=0.0,
)


@dataclass
class Cost:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cache_hit_tokens: int = 0
    cache_miss_tokens: int = 0
    total_tokens: int = 0
    usd: float = 0.0
    peak: bool = False
    model: str = "deepseek-flash"
    estimated: bool = False

    def as_dict(self) -> dict:
        return asdict(self)

    def short(self) -> str:
        return f"${self.usd:.5f}" + (" (est.)" if self.estimated else "")


def cost_from_usage(usage: dict | None, price: PriceModel = DEEPSEEK_FLASH, when: _dt.datetime | None = None) -> Cost:
    """Exact cost from API usage. Missing cache fields are conservatively
    billed as cache-miss prompt tokens."""
    usage = usage or {}
    prompt = int(usage.get("prompt_tokens") or 0)
    completion = int(usage.get("completion_tokens") or 0)
    hit = int(usage.get("prompt_cache_hit_tokens") or 0)
    miss = usage.get("prompt_cache_miss_tokens")
    if miss is None:
        miss = max(0, prompt - hit)
    else:
        miss = int(miss)
        # Some gateways report hit+miss slightly differently from prompt_tokens;
        # bill the larger of the two so a cap is never under-counted.
        if hit + miss < prompt:
            miss += prompt - hit - miss
    total = int(usage.get("total_tokens") or (prompt + completion))
    when = when or _dt.datetime.now(_dt.timezone.utc)
    hit_rate, miss_rate, out_rate = price.rates(when)
    usd = (hit * hit_rate + miss * miss_rate + completion * out_rate) / 1_000_000.0
    return Cost(
        prompt_tokens=prompt,
        completion_tokens=completion,
        cache_hit_tokens=hit,
        cache_miss_tokens=miss,
        total_tokens=total,
        usd=usd,
        peak=price.is_peak(when),
        model=price.name,
    )


def estimate_upper_bound(
    text_chars: int,
    image_count: int,
    max_tokens: int,
    price: PriceModel = DEEPSEEK_FLASH,
    when: _dt.datetime | None = None,
) -> float:
    """Conservative preflight bound: one token per 2.5 characters of prompt
    text, at most 1024 tokens per image (official Vision docs), every prompt
    token billed at the cache-miss rate, and max_tokens of output."""
    _hit, miss_rate, out_rate = price.rates(when)
    prompt_upper = int(text_chars / 2.5) + 1024 * max(0, int(image_count)) + 64
    return (prompt_upper * miss_rate + max_tokens * out_rate) / 1_000_000.0


class DailyBudget:
    """Persistent daily ledger. The ledger lives outside the repo, in
    ~/.blendvoice/budget.json. Thread-safe; atomic writes."""

    def __init__(self, cap_usd: float = 1.0, path: str | os.PathLike | None = None, today: str | None = None):
        self.cap_usd = max(0.0, float(cap_usd))
        self.path = Path(path) if path else Path.home() / ".blendvoice" / "budget.json"
        self._today_override = today
        self._lock = threading.RLock()
        self.requests: list[dict] = []
        self._load()

    def _today(self) -> str:
        if self._today_override:
            return self._today_override
        return _dt.datetime.now().strftime("%Y-%m-%d")

    def _load(self) -> None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        if data.get("date") == self._today():
            self.requests = list(data.get("requests") or [])
        else:
            self.requests = []

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps({"date": self._today(), "requests": self.requests}, indent=1), encoding="utf-8"
            )
            os.replace(tmp, self.path)
        except Exception:
            pass

    @property
    def spent_today(self) -> float:
        with self._lock:
            return round(sum(float(r.get("usd", 0.0)) for r in self.requests), 8)

    @property
    def remaining(self) -> float:
        return max(0.0, self.cap_usd - self.spent_today)

    def can_spend(self, preflight_usd: float) -> tuple[bool, str]:
        with self._lock:
            spent = self.spent_today
            if self.cap_usd <= 0:
                return False, "Daily spending cap is $0.00; raise BLENDVOICE_DAILY_CAP to use the model."
            if spent >= self.cap_usd:
                return False, f"Daily cap reached (${spent:.4f} of ${self.cap_usd:.2f}). Resume tomorrow or raise BLENDVOICE_DAILY_CAP."
            if spent + preflight_usd > self.cap_usd:
                return (
                    False,
                    f"Next request could exceed the daily cap (${spent:.4f} spent + up to ${preflight_usd:.4f} > ${self.cap_usd:.2f}).",
                )
            return True, ""

    def record(self, cost: Cost, purpose: str = "turn") -> None:
        with self._lock:
            self.requests.append(
                {
                    "at": _dt.datetime.now().isoformat(timespec="seconds"),
                    "usd": cost.usd,
                    "tokens": cost.total_tokens,
                    "prompt": cost.prompt_tokens,
                    "completion": cost.completion_tokens,
                    "purpose": purpose,
                }
            )
            self._save()
