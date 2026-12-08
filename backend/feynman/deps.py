"""Process-wide dependencies: settings, DB connections, LLM client."""

import sqlite3
from dataclasses import dataclass
from functools import cached_property
from typing import Callable

from feynman.config import Settings, get_settings
from feynman.db.conn import connect, migrate
from feynman.llm.client import GeminiClient, LLMClient
from feynman.llm.log import db_call_logger


@dataclass
class Deps:
    settings: Settings
    _llm: LLMClient | None = None
    _sim_verifier: Callable[[str], list[str]] | None = None

    def db(self) -> sqlite3.Connection:
        """A new connection per unit of work (request, background task, tool call)."""
        return connect(self.settings.db_path)

    @cached_property
    def llm(self) -> LLMClient:
        if self._llm is not None:
            return self._llm
        return GeminiClient(
            self.gemini_api_key,
            on_call=db_call_logger(self.settings.db_path),
            thinking_levels=self.settings.thinking_levels,
        )

    @property
    def gemini_api_key(self) -> str:
        """The key from the environment or .env, else the one saved from the app (Settings screen)."""
        if self.settings.gemini_api_key:
            return self.settings.gemini_api_key
        path = self.settings.key_path
        return path.read_text().strip() if path.exists() else ""

    def save_gemini_api_key(self, key: str) -> None:
        path = self.settings.key_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(key.strip())
        path.chmod(0o600)
        self.__dict__.pop("llm", None)  # the next call builds a client with the new key

    @cached_property
    def sim_verifier(self) -> Callable[[str], list[str]]:
        """Headless-browser check of generated simulations; tests inject a fake."""
        if self._sim_verifier is not None:
            return self._sim_verifier
        from feynman.sims.verify import verify_html

        return verify_html

    def init_storage(self) -> None:
        for d in (self.settings.feynman_data_dir, self.settings.pdf_dir, self.settings.pages_dir):
            d.mkdir(parents=True, exist_ok=True)
        conn = self.db()
        try:
            migrate(conn)
        finally:
            conn.close()


_deps: Deps | None = None


def get_deps() -> Deps:
    global _deps
    if _deps is None:
        _deps = Deps(settings=get_settings())
        _deps.init_storage()
    return _deps


def set_deps(deps: Deps) -> None:
    """Used by tests to inject settings pointing at a temp dir and a FakeLLM."""
    global _deps
    _deps = deps
    deps.init_storage()
