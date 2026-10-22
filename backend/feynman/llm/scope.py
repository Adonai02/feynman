"""Which session and concept an LLM call belongs to, for the call log.

Set it only around synchronous code with no `yield` inside: a context variable does not
survive a generator suspension or a hop to another thread.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Iterator, TypedDict


class Scope(TypedDict):
    session_id: int | None
    concept_id: int | None


_scope: ContextVar[Scope] = ContextVar("llm_scope", default={"session_id": None, "concept_id": None})


def current() -> Scope:
    return _scope.get()


@contextmanager
def llm_scope(session_id: int | None = None, concept_id: int | None = None) -> Iterator[None]:
    token = _scope.set({"session_id": session_id, "concept_id": concept_id})
    try:
        yield
    finally:
        _scope.reset(token)
