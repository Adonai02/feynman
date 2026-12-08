# Next steps

What is planned after 2026-10-21, in rough order. The design reasons live in [`FEYNMAN_DESIGN.md`](../FEYNMAN_DESIGN.md); how things are built lives in [`BACKEND.md`](BACKEND.md) and [`FRONTEND.md`](FRONTEND.md). Simulation work has its own list in FEYNMAN_DESIGN §9.4, and open research questions are in §10.

Already done (2026-10-21): cost per call, including thinking tokens (`llm_calls.cost_usd`, `llm/pricing.py`); thinking level per purpose (`THINKING_LEVELS`); the exact request and response of every call (`llm_payloads`, `python -m feynman.cli calls`); calls tagged with session and concept; and sessions the learner leaves open are closed when the next one starts.

---

## 0. After the 2026-11-16 evidence review

Done on the `product-v2` branch (FEYNMAN_DESIGN §13): retrieval-first reviews, reply budgets per phase, three-pass mastery, per-idea judge with a reference answer, confidence with graded answers, spacing-aware exam cap, practice exams, Today home, key setup in the app, deleting courses and decks, session history with cost.

Before anything else:
1. **Use it for two weeks and read the four measures in FEYNMAN_DESIGN §13.10**, first of all whether lessons now reach a graded check.
2. **Run `cd backend && uv run python -m evals.run_evals --only judge,tutor` once** on the new judge prompt and tutor rules. Nothing in this branch was run against the live model: the tests use the scripted `FakeLLM`. The judge eval set labels are still drafts.
3. **Try `JUDGE_SAMPLES=3`** on the judge eval and compare agreement and cost.
4. **Tune** the reply budgets (`tutor/phases.py:TURN_BUDGET`) and the pass penalty from real sessions.

Candidates with evidence, not built: a hint button (so asking for a hint cannot be graded as an answer), one opt-in reminder at a time the learner picks, photo of a derivation as transcribe → confirm → grade.

## 1. Costs

1. **Baseline.** Run `make eval` (`--only judge,tutor` is enough) and a real study session, then `python -m feynman.cli usage --session N`. This gives the real cost per purpose and per session (FEYNMAN_DESIGN §10).
2. **Tune thinking levels.** Every purpose uses the model's default (high, dynamic) today. Candidates for `low`: `sidechat`, `search_web`, `rubric`, `check_item`, `describe`. Keep `judge` and `tutor` at the default unless evals show no loss. Change one purpose at a time and compare eval scores and cost.
3. **Thought summaries (optional).** Requesting `include_thoughts` would put Gemini's reasoning summary in `llm_payloads`, which helps when checking why the judge gave a grade. It changes what comes back in the message parts, so test it with the tutor's history handling first.

## 2. Open-weight models

Goal: lower cost and less dependence on one provider, without losing tutor or judge quality.

### Current models (prices per 1M tokens, input / output, checked 2026-10-21)

| Role | Model | Used for | Price |
|---|---|---|---|
| `TUTOR_MODEL` | `gemini-3.1-pro-preview` | Tutor, open-topic drafting, last simulation repair | $2.00 / $12.00 (above 200k context: $4 / $18) |
| `UTILITY_MODEL` | `gemini-3.8-flash` | Figure descriptions (images), extraction, merge, rubrics, check questions, judge, web search, simulations | $0.75 / $3.75, **$1.50 / $7.50 from 2027-01-01** |
| `CHEAP_MODEL` | `gemini-3.5-flash-lite` | Side chats | $0.30 / $2.50 |
| Search | Gemini Google Search grounding | `search_web` | 5,000 free per month, then $14 per 1,000 |

### Candidates (cheapest OpenRouter provider; all have public weights and tool calling)

| Role | Model | Price | Images | License |
|---|---|---|---|---|
| Tutor | Kimi K3 | ~$3 / $15 (Moonshot list price) | ✓ | custom |
| Tutor | GLM-5.3 | $0.70 / $2.20 | ✗ | custom |
| Tutor | DeepSeek V4 Pro | $0.38 / $0.76 | ✗ | MIT |
| Tutor | Qwen3.8-2.4T-A95B | $2 / $6 | ✗ | custom |
| Utility | GLM-5.3-Flash | $0.15 / $0.50 | ✓ | MIT |
| Utility | Qwen3.8-Flash (Flash-Next) | $0.15 / $0.47 | ✓ | custom |
| Utility | DeepSeek V4.1 Flash | $0.03–0.15 / $0.14–0.60 | ✓ | MIT |
| Cheap | Gemma 4 26B-A4B | $0.08 / $0.26 (free tier exists) | ✓ | Apache 2.0 |
| Cheap | Qwen3.6-35B-A3B | $0.10 / $0.95 | ✓ | Apache-style |
| Cheap | Qwen3.8-27B | $0.04 / $1.35 | ✓ | Apache 2.0 |

The cheap candidates run locally on a Mac with enough unified memory (about 32 GB for a 4-bit 26–35B mixture-of-experts model).

### Code changes
1. **`OpenAICompatClient`** next to `GeminiClient`, implementing the `LLMClient` protocol. One client covers OpenRouter, Together, Fireworks, vLLM, llama.cpp, LM Studio and Ollama. Each role picks a provider, e.g. `UTILITY_MODEL=openrouter:z-ai/glm-5.3-flash`. Logging, cost and scope already live in `db_call_logger`, so the new client only has to fill the same record; add the new models to `llm/pricing.py`.
2. **Replace search grounding.** `google_search=True` only exists on Gemini. Options: a search API (Tavily, Brave, Exa) or SearXNG run locally, with the model summarizing the results and citing them. Or keep `search_web` alone on Gemini Flash-Lite.
3. **Structured output.** The judge, extraction and rubrics use `response_schema`. Choose providers that enforce a JSON schema, and keep the Pydantic validation as a backup.
4. **A separate `JUDGE_MODEL`** (the setting exists since 2026-11-16). Grading is the only thing that writes mastery (§5.3.1), so it shouldn't change just because the utility model does. Check any new judge against your grade overrides.
5. **Compare with evals.** Run `run_evals.py` per role on Gemini, then on the candidate. Also replay real calls from `llm_payloads` (e.g. the tutor turns and judge calls of a real session) against the candidate and compare the answers.

### Order
1. Cheap model first: low risk, and it could run locally.
2. Utility model before 2027-01-01, when Gemini Flash doubles in price. This is the biggest saving.
3. Tutor last, and only if evals show it holds up. For a single user the tutor's quality matters more than its cost.

## 3. Sessions UI

- Done 2026-11-16: past sessions with checks passed and cost are listed on the Progress tab.
- **Cost by purpose for one session.** `GET /sessions/{id}/usage` has the breakdown; the UI shows only the total.

## 4. Storage housekeeping

- **`llm_payloads` size.** Plain JSON, about 9 KB per tutor turn. Add `calls prune --older-than DAYS` if `data/feynman.db` grows too large. Keep payloads that eval or replay sets refer to.
- **`checkpoints.db`.** It grows with every tutor step and is only needed to resume an open session. Prune the threads of ended sessions after making sure `tutor_state` handles a missing checkpoint.
