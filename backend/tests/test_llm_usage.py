from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from feynman.db import repo
import feynman.llm.client as client_mod
from feynman.llm import scope
from feynman.llm.client import GeminiClient, _usage_from
from feynman.llm.log import db_call_logger
from feynman.llm.pricing import cost_usd
from feynman.llm.types import InlineImage, Message, Part, ToolSpec, Usage

OCT = datetime(2026, 10, 21, tzinfo=timezone.utc)
JAN = datetime(2027, 1, 2, tzinfo=timezone.utc)


def gemini_response(queries=None, **usage):
    fields = dict(
        prompt_token_count=None,
        candidates_token_count=None,
        thoughts_token_count=None,
        cached_content_token_count=None,
        tool_use_prompt_token_count=None,
    )
    fields.update(usage)
    grounding = SimpleNamespace(web_search_queries=queries, grounding_chunks=None) if queries else None
    candidate = SimpleNamespace(
        content=SimpleNamespace(parts=[SimpleNamespace(text="ok", thought=None, thought_signature=None, function_call=None)]),
        grounding_metadata=grounding,
    )
    return SimpleNamespace(usage_metadata=SimpleNamespace(**fields), candidates=[candidate], prompt_feedback=None)


def test_usage_counts_thinking_cache_and_searches():
    resp = gemini_response(
        queries=["a* heuristic", "admissible"],
        prompt_token_count=1000,
        candidates_token_count=50,
        thoughts_token_count=400,
        cached_content_token_count=600,
        tool_use_prompt_token_count=300,
    )
    assert _usage_from(resp) == Usage(
        input_tokens=1000,
        output_tokens=50,
        thinking_tokens=400,
        cached_tokens=600,
        tool_prompt_tokens=300,
        search_queries=2,
    )


def test_thinking_is_billed_as_output():
    visible = cost_usd("gemini-3.1-pro-preview", Usage(input_tokens=0, output_tokens=1000), OCT)
    with_thinking = cost_usd("gemini-3.1-pro-preview", Usage(input_tokens=0, output_tokens=1000, thinking_tokens=3000), OCT)
    assert visible == pytest.approx(0.012)
    assert with_thinking == pytest.approx(0.048)


def test_cached_and_tool_prompt_tokens():
    # 1M prompt, of which 400k cached, plus 100k of search results: 700k at $0.75 + 400k at $0.075
    usage = Usage(input_tokens=1_000_000, cached_tokens=400_000, tool_prompt_tokens=100_000, output_tokens=0)
    assert cost_usd("gemini-3.8-flash", usage, OCT) == pytest.approx(0.525 + 0.03)


def test_pro_long_context_rates():
    short = Usage(input_tokens=200_000, output_tokens=1_000_000)
    long = Usage(input_tokens=200_001, output_tokens=1_000_000)
    assert cost_usd("gemini-3.1-pro-preview", short, OCT) == pytest.approx(0.4 + 12.0)
    assert cost_usd("gemini-3.1-pro-preview", long, OCT) == pytest.approx(200_001 * 4.0 / 1e6 + 18.0)


def test_flash_price_change_on_new_year():
    usage = Usage(input_tokens=1_000_000, output_tokens=1_000_000)
    assert cost_usd("gemini-3.8-flash", usage, OCT) == pytest.approx(4.5)
    assert cost_usd("gemini-3.8-flash", usage, JAN) == pytest.approx(9.0)


def test_unknown_model_has_no_cost():
    assert cost_usd("some-open-model", Usage(input_tokens=10, output_tokens=10), OCT) is None


def test_thinking_level_only_for_configured_purpose(monkeypatch):
    client = GeminiClient("key", thinking_levels={"sidechat": "low"})
    configs = {}

    def fake_generate(*, model, contents, config):
        configs[len(configs)] = config
        return gemini_response(prompt_token_count=10, candidates_token_count=2)

    monkeypatch.setattr(client._client.models, "generate_content", fake_generate)
    msg = [Message(role="user", parts=[Part(text="hi")])]
    client.generate(purpose="sidechat", model="gemini-3.5-flash-lite", messages=msg)
    client.generate(purpose="tutor", model="gemini-3.1-pro-preview", messages=msg)
    assert configs[0].thinking_config.thinking_level.value == "LOW"
    assert configs[1].thinking_config is None


def test_logger_stores_tokens_and_cost(deps, conn):
    log = db_call_logger(deps.settings.db_path)
    log(
        {
            "purpose": "tutor",
            "model": "gemini-3.1-pro-preview",
            "input_tokens": 1000,
            "output_tokens": 100,
            "thinking_tokens": 900,
            "thinking_level": "high",
            "latency_ms": 5,
            "error": None,
        }
    )
    log({"purpose": "tutor", "model": "gemini-3.1-pro-preview", "latency_ms": 5, "error": "429"})
    log({"purpose": "x", "model": "unknown-model", "input_tokens": 5, "output_tokens": 5, "latency_ms": 1, "error": None})

    row = conn.execute("SELECT * FROM llm_calls WHERE error IS NULL AND purpose = 'tutor'").fetchone()
    assert (row["thinking_tokens"], row["thinking_level"]) == (900, "high")
    assert row["cost_usd"] == pytest.approx((1000 * 2 + 1000 * 12) / 1e6)

    summary = {(r["purpose"], r["model"]): r for r in repo.usage_summary(conn)}
    tutor = summary[("tutor", "gemini-3.1-pro-preview")]
    assert (tutor["calls"], tutor["errors"], tutor["unpriced"]) == (2, 1, 0)
    assert summary[("x", "unknown-model")]["unpriced"] == 1


def test_payload_keeps_exact_request_and_response(deps, conn, monkeypatch):
    client = GeminiClient("key", on_call=db_call_logger(deps.settings.db_path), thinking_levels={"describe": "low"})
    monkeypatch.setattr(
        client._client.models,
        "generate_content",
        lambda **kw: gemini_response(prompt_token_count=10, candidates_token_count=2, thoughts_token_count=5),
    )
    tool = ToolSpec(name="search_course", description="d", parameters={"type": "object", "properties": {}})
    msg = Message(role="user", parts=[Part(text="what is on this slide?"), Part(image=InlineImage(path="/tmp/p1.png"))])
    monkeypatch.setattr(client_mod, "_to_gemini_content", lambda m: m)  # don't read the image file
    with scope.llm_scope(session_id=7, concept_id=3):
        client.generate(purpose="describe", model="gemini-3.8-flash", system="You describe figures.", messages=[msg], tools=[tool])

    call = repo.get_llm_call(conn, conn.execute("SELECT MAX(id) FROM llm_calls").fetchone()[0])
    assert (call["session_id"], call["concept_id"], call["thinking_tokens"]) == (7, 3, 5)
    req = call["request"]
    assert req["system"] == "You describe figures."
    assert req["thinking_level"] == "low"
    assert [t["name"] for t in req["tools"]] == ["search_course"]
    assert req["messages"][0]["parts"][1]["image"] == {"mime_type": "image/png", "path": "/tmp/p1.png"}
    assert call["response"]["message"]["parts"][0]["text"] == "ok"


def test_failed_request_keeps_request_without_response(deps, conn):
    log = db_call_logger(deps.settings.db_path)
    log({"purpose": "judge", "model": "gemini-3.8-flash", "latency_ms": 1, "error": "500", "request": {"system": "s"}})
    log({"purpose": "judge", "model": "gemini-3.8-flash", "latency_ms": 1, "error": None})  # no payload given
    first, second = repo.list_llm_calls(conn)[::-1]
    assert repo.get_llm_call(conn, first["id"])["request"] == {"system": "s"}
    assert repo.get_llm_call(conn, first["id"])["response"] is None
    assert repo.get_llm_call(conn, second["id"])["request"] is None
    assert first["session_id"] is None


def test_usage_summary_for_one_session(deps, conn):
    log = db_call_logger(deps.settings.db_path)
    base = {"model": "gemini-3.5-flash-lite", "input_tokens": 100, "output_tokens": 10, "latency_ms": 1, "error": None}
    with scope.llm_scope(session_id=1):
        log({**base, "purpose": "sidechat"})
        with scope.llm_scope(session_id=2, concept_id=9):
            log({**base, "purpose": "tutor"})
        log({**base, "purpose": "sidechat"})
    log({**base, "purpose": "extract"})
    assert [(r["purpose"], r["calls"]) for r in repo.usage_summary(conn, 1)] == [("sidechat", 2)]
    assert [(r["purpose"], r["calls"]) for r in repo.usage_summary(conn, 2)] == [("tutor", 1)]
    assert sum(r["calls"] for r in repo.usage_summary(conn)) == 4


def test_dropped_connection_is_retried(monkeypatch):
    import httpx

    client = GeminiClient("key", max_retries=2)
    calls = []

    def flaky(**kw):
        calls.append(1)
        if len(calls) < 3:
            raise httpx.ConnectError("connection reset")
        return gemini_response(prompt_token_count=10, candidates_token_count=2)

    monkeypatch.setattr(client._client.models, "generate_content", flaky)
    monkeypatch.setattr(client_mod.time, "sleep", lambda s: None)
    msg = [Message(role="user", parts=[Part(text="hi")])]
    assert client.generate(purpose="tutor", model="gemini-3.1-pro-preview", messages=msg).text == "ok"
    assert len(calls) == 3

    calls.clear()
    monkeypatch.setattr(client._client.models, "generate_content", lambda **kw: (_ for _ in ()).throw(httpx.ReadTimeout("slow")))
    with pytest.raises(client_mod.LLMError, match="could not reach Gemini"):
        client.generate(purpose="tutor", model="gemini-3.1-pro-preview", messages=msg)
