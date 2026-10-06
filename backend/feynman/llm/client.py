import base64
import time
from pathlib import Path
from typing import Callable, Protocol

from pydantic import BaseModel

from feynman.llm.types import (
    FunctionCall,
    LLMResponse,
    Message,
    Part,
    Source,
    ToolSpec,
    Usage,
)

CallLogger = Callable[[dict], None]


class LLMError(RuntimeError):
    pass


class LLMClient(Protocol):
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
    ) -> LLMResponse: ...


class GeminiClient:
    """Thin wrapper over google-genai's generate_content.

    Always send the model's full returned message back in history: its parts carry
    thought signatures that Gemini 3 requires across tool-calling turns.
    """

    RETRYABLE = (429, 500, 502, 503, 504)

    def __init__(self, api_key: str, on_call: CallLogger | None = None, max_retries: int = 4):
        from google import genai

        if not api_key:
            raise LLMError("GEMINI_API_KEY is not set")
        self._client = genai.Client(api_key=api_key)
        self._on_call = on_call
        self._max_retries = max_retries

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
        from google.genai import errors, types

        gemini_tools: list[types.Tool] = []
        if tools:
            gemini_tools.append(
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(
                            name=t.name, description=t.description, parameters_json_schema=t.parameters
                        )
                        for t in tools
                    ]
                )
            )
        if google_search:
            gemini_tools.append(types.Tool(google_search=types.GoogleSearch()))

        config = types.GenerateContentConfig(
            system_instruction=system,
            tools=gemini_tools or None,
            temperature=temperature,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True) if tools else None,
        )
        if response_schema is not None:
            config.response_mime_type = "application/json"
            config.response_json_schema = response_schema.model_json_schema()

        contents = [_to_gemini_content(m) for m in messages]

        start = time.monotonic()
        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            try:
                resp = self._client.models.generate_content(model=model, contents=contents, config=config)
                break
            except errors.APIError as e:
                last_error = e
                if getattr(e, "code", None) in self.RETRYABLE and attempt < self._max_retries:
                    time.sleep(min(2**attempt, 20))
                    continue
                self._log(purpose, model, None, start, str(e))
                raise LLMError(f"{purpose}: Gemini API error: {e}") from e
        else:  # pragma: no cover
            raise LLMError(str(last_error))

        usage = Usage(
            input_tokens=getattr(resp.usage_metadata, "prompt_token_count", None) if resp.usage_metadata else None,
            output_tokens=getattr(resp.usage_metadata, "candidates_token_count", None) if resp.usage_metadata else None,
        )
        self._log(purpose, model, usage, start, None)

        if not resp.candidates or resp.candidates[0].content is None:
            raise LLMError(f"{purpose}: empty response (finish/prompt feedback: {resp.prompt_feedback})")
        candidate = resp.candidates[0]
        message = _from_gemini_content(candidate.content)

        parsed = None
        if response_schema is not None:
            try:
                parsed = response_schema.model_validate_json(message.text)
            except Exception as e:
                raise LLMError(f"{purpose}: could not parse structured output: {e}\n{message.text[:500]}") from e

        sources: list[Source] = []
        gm = candidate.grounding_metadata
        if gm and gm.grounding_chunks:
            for chunk in gm.grounding_chunks:
                if chunk.web and chunk.web.uri:
                    sources.append(Source(url=chunk.web.uri, title=chunk.web.title))

        return LLMResponse(message=message, parsed=parsed, sources=sources, usage=usage)

    def _log(self, purpose: str, model: str, usage: Usage | None, start: float, error: str | None) -> None:
        if self._on_call is None:
            return
        self._on_call(
            {
                "purpose": purpose,
                "model": model,
                "input_tokens": usage.input_tokens if usage else None,
                "output_tokens": usage.output_tokens if usage else None,
                "latency_ms": int((time.monotonic() - start) * 1000),
                "error": error,
            }
        )


def _to_gemini_content(message: Message):
    from google.genai import types

    parts = []
    for p in message.parts:
        sig = base64.b64decode(p.thought_signature) if p.thought_signature else None
        if p.function_call:
            gp = types.Part(
                function_call=types.FunctionCall(
                    id=p.function_call.id, name=p.function_call.name, args=p.function_call.args
                )
            )
        elif p.function_response:
            gp = types.Part(
                function_response=types.FunctionResponse(
                    id=p.function_response.id,
                    name=p.function_response.name,
                    response=p.function_response.response,
                )
            )
        elif p.image:
            gp = types.Part.from_bytes(data=Path(p.image.path).read_bytes(), mime_type=p.image.mime_type)
        else:
            gp = types.Part(text=p.text or "", thought=p.thought or None)
        if sig:
            gp.thought_signature = sig
        parts.append(gp)
    return types.Content(role=message.role, parts=parts)


def _from_gemini_content(content) -> Message:
    parts: list[Part] = []
    for gp in content.parts or []:
        sig = base64.b64encode(gp.thought_signature).decode() if gp.thought_signature else None
        if gp.function_call:
            parts.append(
                Part(
                    function_call=FunctionCall(
                        id=gp.function_call.id, name=gp.function_call.name, args=dict(gp.function_call.args or {})
                    ),
                    thought_signature=sig,
                )
            )
        elif gp.text is not None:
            parts.append(Part(text=gp.text, thought=bool(gp.thought), thought_signature=sig))
        elif sig:
            # Signature-only part: keep it so it is replayed.
            parts.append(Part(text="", thought_signature=sig))
    return Message(role="model", parts=parts)
