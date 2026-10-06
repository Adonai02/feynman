"""Scripted LLM for tests. No network.

Queue responses per purpose:

    fake = FakeLLM()
    fake.queue("judge", parsed=JudgeVerdict(...))
    fake.queue("tutor", text="Predict what happens...")
    fake.queue("tutor", calls=[("advance_phase", {"to": "EXPLAIN", "reason": "..."})])

A purpose may also have a handler `fn(request) -> LLMResponse` for dynamic replies.
"""

import itertools
from collections import defaultdict, deque
from typing import Any, Callable

from pydantic import BaseModel

from feynman.llm.types import FunctionCall, LLMResponse, Message, Part, Source, ToolSpec


class FakeLLM:
    def __init__(self) -> None:
        self._queues: dict[str, deque[LLMResponse]] = defaultdict(deque)
        self._handlers: dict[str, Callable[[dict], LLMResponse]] = {}
        self.requests: list[dict] = []
        self._ids = itertools.count(1)

    def queue(
        self,
        purpose: str,
        *,
        text: str | None = None,
        calls: list[tuple[str, dict[str, Any]]] | None = None,
        parsed: BaseModel | None = None,
        sources: list[Source] | None = None,
    ) -> "FakeLLM":
        parts: list[Part] = []
        if text is not None:
            parts.append(Part(text=text))
        for name, args in calls or []:
            parts.append(Part(function_call=FunctionCall(id=f"call-{next(self._ids)}", name=name, args=args)))
        if parsed is not None:
            parts.append(Part(text=parsed.model_dump_json()))
        self._queues[purpose].append(
            LLMResponse(message=Message(role="model", parts=parts), parsed=parsed, sources=sources or [])
        )
        return self

    def handle(self, purpose: str, fn: Callable[[dict], LLMResponse]) -> "FakeLLM":
        self._handlers[purpose] = fn
        return self

    def pending(self, purpose: str) -> int:
        return len(self._queues[purpose])

    def generate(
        self,
        *,
        purpose: str,
        model: str,
        messages: list[Message],
        system: str | None = None,
        tools: list[ToolSpec] | None = None,
        response_schema: type[BaseModel] | None = None,
        google_search: bool = False,
        temperature: float | None = None,
    ) -> LLMResponse:
        request = {
            "purpose": purpose,
            "model": model,
            "messages": messages,
            "system": system,
            "tools": [t.name for t in tools or []],
            "google_search": google_search,
        }
        self.requests.append(request)
        if self._queues[purpose]:
            return self._queues[purpose].popleft()
        if purpose in self._handlers:
            return self._handlers[purpose](request)
        raise AssertionError(f"FakeLLM: no scripted response for purpose '{purpose}'")
