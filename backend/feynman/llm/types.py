"""Provider-neutral message types.

Messages are stored in LangGraph checkpoints and in SQLite, so everything here
must round-trip through plain JSON (`model_dump(mode="json")`).
"""

from typing import Any, Literal

from pydantic import BaseModel, Field


class FunctionCall(BaseModel):
    id: str | None = None
    name: str
    args: dict[str, Any] = Field(default_factory=dict)


class FunctionResponse(BaseModel):
    id: str | None = None
    name: str
    response: dict[str, Any]


class InlineImage(BaseModel):
    mime_type: str = "image/png"
    path: str


class Part(BaseModel):
    text: str | None = None
    function_call: FunctionCall | None = None
    function_response: FunctionResponse | None = None
    image: InlineImage | None = None
    thought: bool = False
    # Gemini 3 returns opaque signatures that must be sent back unchanged in
    # later turns of a tool-using conversation. Stored base64-encoded.
    thought_signature: str | None = None


class Message(BaseModel):
    role: Literal["user", "model"]
    parts: list[Part]

    @classmethod
    def user(cls, text: str) -> "Message":
        return cls(role="user", parts=[Part(text=text)])

    @classmethod
    def model_text(cls, text: str) -> "Message":
        return cls(role="model", parts=[Part(text=text)])

    @property
    def text(self) -> str:
        return "".join(p.text for p in self.parts if p.text and not p.thought)

    @property
    def function_calls(self) -> list[FunctionCall]:
        return [p.function_call for p in self.parts if p.function_call]


class ToolSpec(BaseModel):
    name: str
    description: str
    parameters: dict[str, Any]


class Source(BaseModel):
    url: str
    title: str | None = None


class Usage(BaseModel):
    input_tokens: int | None = None  # whole prompt, cached tokens included
    output_tokens: int | None = None  # visible output only
    thinking_tokens: int | None = None  # billed at the output rate
    cached_tokens: int | None = None  # part of input_tokens billed at the cache rate
    tool_prompt_tokens: int | None = None  # e.g. search results fed back to the model, billed as input
    search_queries: int | None = None  # grounding searches, billed per query


class LLMResponse(BaseModel):
    message: Message
    parsed: Any = None
    sources: list[Source] = Field(default_factory=list)
    usage: Usage = Field(default_factory=Usage)

    @property
    def text(self) -> str:
        return self.message.text

    @property
    def function_calls(self) -> list[FunctionCall]:
        return self.message.function_calls
