from functools import lru_cache
from pathlib import Path
from string import Template

_DIR = Path(__file__).parent


@lru_cache
def _raw(name: str) -> str:
    return (_DIR / f"{name}.md").read_text()


def load_prompt(prompt_name: str, /, **values: object) -> str:
    """Load prompts/<prompt_name>.md and substitute $placeholders."""
    return Template(_raw(prompt_name)).substitute({k: str(v) for k, v in values.items()})
