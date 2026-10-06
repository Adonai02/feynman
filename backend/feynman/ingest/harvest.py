import re

_BULLETS = {"●", "○", "•", "-", "▪", "■"}
_TERMINAL = (".", "?", "!", ":", ";")
_Q_PREFIX = re.compile(r"^(Q\s*[:.)]|Question\s*:)\s*", re.IGNORECASE)
_QUESTION_START = re.compile(r"^(Q\s*[:.)]|Why|What|How|When|Where|Which|Who|Can|Could|Is|Are|Does|Do|Under what)\b")


def _paragraphs(text: str) -> list[str]:
    """Re-join lines that PDF extraction wrapped mid-sentence."""
    lines = text.splitlines()
    # The first line of a slide is its title; never glue it onto the body.
    paragraphs: list[str] = [lines[0].strip()] if lines and lines[0].strip() else []
    current = ""
    for raw in lines[1:]:
        line = raw.strip()
        if not line or line in _BULLETS or re.fullmatch(r"\d+\.?", line) or re.fullmatch(r"[a-z]\.", line):
            if current:
                paragraphs.append(current)
            current = ""
            continue
        if current and not current.endswith(_TERMINAL) and not _QUESTION_START.match(line):
            current = f"{current} {line}"
        else:
            if current:
                paragraphs.append(current)
            current = line
    if current:
        paragraphs.append(current)
    return paragraphs


def harvest_questions(text: str) -> list[str]:
    """Collect the lecturer's own prompts (sentences ending in '?') from slide text."""
    out: list[str] = []
    seen: set[str] = set()
    paragraphs = _paragraphs(text)
    for p_idx, para in enumerate(paragraphs):
        para = _Q_PREFIX.sub("", para)
        sentences = re.split(r"(?<=[.?!])\s+", para)
        for i, s in enumerate(sentences):
            if not s.endswith("?"):
                continue
            # Keep a following hint sentence with its question ("Hint: ...").
            if i + 1 < len(sentences) and sentences[i + 1].lower().startswith("hint"):
                s = f"{s} {sentences[i + 1]}"
            # Very short questions ("why?") need the preceding sentence for context.
            if len(s) < 12:
                if i > 0:
                    s = f"{sentences[i - 1]} {s}"
                elif p_idx > 1:
                    s = f"{paragraphs[p_idx - 1]} {s}"
            s = re.sub(r"\s+", " ", s).strip()
            if len(s) >= 8 and s.lower() not in seen:
                seen.add(s.lower())
                out.append(s)
    return out
