"""Scripted vision-model adapter for offline tests (no network, no API key).

Tests that use this adapter exercise the REAL agent loop, REAL safety gate and
REAL Blender input on the real Blender 2.79 window, but the "model" replies are
fixed by the test. Such runs are labelled "simulated planner + real Blender" in
the test reports.
"""

from __future__ import annotations

import asyncio
from typing import AsyncIterator

from blendvoice.pricing import DEEPSEEK_FLASH, cost_from_usage


class FakeAdapter:
    def __init__(self, replies: list[str], key: str | None = "test-key", delay: float = 0.0, chunk: int = 23, usage: dict | None = None):
        self.replies = list(replies)
        self.requests: list[list[dict]] = []
        self.max_tokens_seen: list[int] = []
        self._key = key
        self.delay = delay
        self.chunk = chunk
        self.usage = usage or {"prompt_tokens": 1500, "completion_tokens": 120, "prompt_cache_miss_tokens": 1200, "prompt_cache_hit_tokens": 300, "total_tokens": 1620}
        self.last_usage: dict = {}
        self.price = DEEPSEEK_FLASH
        self.streams_finished = 0
        self.streams_cancelled = 0

    async def stream(self, messages: list[dict], max_tokens: int = 700, cancel_event=None) -> AsyncIterator[str]:
        self.requests.append(messages)
        self.max_tokens_seen.append(max_tokens)
        reply = self.replies.pop(0) if self.replies else '{"action":"done","summary":"script exhausted"}'
        try:
            for i in range(0, len(reply), self.chunk):
                if self.delay:
                    await asyncio.sleep(self.delay)
                else:
                    await asyncio.sleep(0)
                yield reply[i : i + self.chunk]
            self.last_usage = dict(self.usage)
            self.streams_finished += 1
        except asyncio.CancelledError:
            self.streams_cancelled += 1
            raise

    async def aclose(self) -> None:
        return None

    def cost(self, usage: dict | None = None, estimated_input_chars: int = 0, estimated_output_chars: int = 0):
        return cost_from_usage(usage if usage is not None else self.last_usage, self.price)
