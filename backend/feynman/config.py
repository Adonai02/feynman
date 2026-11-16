from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", REPO_ROOT / "backend" / ".env"),
        env_prefix="",
        extra="ignore",
    )

    gemini_api_key: str = ""
    feynman_data_dir: Path = REPO_ROOT / "data"
    feynman_eval_pdf_dir: Path | None = None  # used only by `make eval`

    # Model ids change often; verify against https://ai.google.dev/gemini-api/docs/models
    tutor_model: str = "gemini-3.1-pro-preview"
    utility_model: str = "gemini-3.8-flash"
    cheap_model: str = "gemini-3.5-flash-lite"
    # Grading is the only writer of mastery, so it has its own setting: changing the utility model
    # must not silently change the grader. Empty = use UTILITY_MODEL.
    judge_model: str = ""
    # Judge runs per answer. With more than one the middle verdict is kept and disagreement marks the
    # grade as uncertain. 3 costs three judge calls per attempt.
    judge_samples: int = 1
    # LLM purpose -> thinking level ("minimal" | "low" | "medium" | "high"), e.g. THINKING_LEVELS={"sidechat":"low"}.
    # Purposes not listed use the model's default. Not every model accepts every level.
    thinking_levels: dict[str, str] = {}

    render_dpi: int = 150
    judge_pass_threshold: float = 0.7
    default_session_minutes: int = 40
    minutes_per_review: int = 8
    minutes_per_new_concept: int = 15
    max_tool_rounds_per_turn: int = 8
    describe_workers: int = 4
    sims_enabled: bool = True
    sim_wait_seconds: int = 20

    @field_validator("feynman_data_dir")
    @classmethod
    def _resolve_data_dir(cls, v: Path) -> Path:
        # Relative paths in .env are relative to the repo root, not the process cwd.
        return v if v.is_absolute() else (REPO_ROOT / v).resolve()

    @property
    def grader_model(self) -> str:
        return self.judge_model or self.utility_model

    @property
    def db_path(self) -> Path:
        return self.feynman_data_dir / "feynman.db"

    @property
    def checkpoints_path(self) -> Path:
        return self.feynman_data_dir / "checkpoints.db"

    @property
    def key_path(self) -> Path:
        """A Gemini key entered in the app. The data dir is git-ignored; the file is owner-readable only."""
        return self.feynman_data_dir / "gemini_api_key"

    @property
    def pdf_dir(self) -> Path:
        return self.feynman_data_dir / "pdfs"

    @property
    def pages_dir(self) -> Path:
        return self.feynman_data_dir / "pages"


@lru_cache
def get_settings() -> Settings:
    return Settings()
