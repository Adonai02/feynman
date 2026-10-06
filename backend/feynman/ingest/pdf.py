import re
from dataclasses import dataclass, field
from pathlib import Path

import pymupdf

URL_RE = re.compile(r"https?://[^\s)>\]]+")

# Calibrated on PSR week 3: the reachability-graph slide has 38 chars + 1 image,
# jump-point-search grid slides have images and 7-20 drawings, and the Dijkstra
# proof slides have ~33 vector drawings. Plain bullet slides have 3-5 drawings.
MIN_TEXT_CHARS = 150
MAX_PLAIN_DRAWINGS = 10


@dataclass
class RenderedPage:
    page_no: int
    text: str
    image_path: Path
    is_figure_heavy: bool
    links: list[str] = field(default_factory=list)


def is_figure_heavy(text: str, n_images: int, n_drawings: int) -> bool:
    return len(text.strip()) < MIN_TEXT_CHARS or n_images > 0 or n_drawings > MAX_PLAIN_DRAWINGS


def render_pdf(pdf_path: Path, out_dir: Path, dpi: int = 150) -> list[RenderedPage]:
    out_dir.mkdir(parents=True, exist_ok=True)
    pages: list[RenderedPage] = []
    with pymupdf.open(pdf_path) as doc:
        for i, page in enumerate(doc):
            page_no = i + 1
            text = page.get_text().strip()
            image_path = out_dir / f"{page_no}.png"
            page.get_pixmap(dpi=dpi).save(image_path)
            links: list[str] = []
            for url in [l["uri"] for l in page.get_links() if l.get("uri")] + URL_RE.findall(text):
                # Text-layer URLs can be cut where the slide wrapped them; drop prefixes of known links.
                if url not in links and not any(known.startswith(url) for known in links):
                    links.append(url)
            pages.append(
                RenderedPage(
                    page_no=page_no,
                    text=text,
                    image_path=image_path,
                    is_figure_heavy=is_figure_heavy(text, len(page.get_images()), len(page.get_drawings())),
                    links=links,
                )
            )
    return pages


def short_name_for(filename: str) -> str:
    """'w03-01 Search-Based Navigation Planning.pdf' -> 'w03-01'; otherwise a trimmed stem."""
    stem = Path(filename).stem
    first = stem.split()[0] if stem.split() else stem
    if re.fullmatch(r"[\w.-]{2,16}", first) and any(ch.isdigit() for ch in first):
        return first
    return stem[:24].strip()
