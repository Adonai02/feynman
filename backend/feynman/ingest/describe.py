from pathlib import Path

from feynman.llm.client import LLMClient
from feynman.llm.types import InlineImage, Message, Part
from feynman.prompts import load_prompt


def describe_figure(llm: LLMClient, model: str, image_path: Path, text: str) -> str | None:
    prompt = load_prompt("describe", text=text or "(no text)")
    resp = llm.generate(
        purpose="describe",
        model=model,
        messages=[Message(role="user", parts=[Part(image=InlineImage(path=str(image_path))), Part(text=prompt)])],
    )
    out = resp.text.strip()
    if not out or out.upper().startswith("NO_FIGURE"):
        return None
    return out
