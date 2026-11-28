import logging
import re
from collections import Counter
from pathlib import Path
import fitz  # PyMuPDF

logger = logging.getLogger(__name__)


def extract_transcript_text(pdf_path: str | Path) -> tuple[str, dict]:
    """
    Extracts clean text from a concall transcript PDF.
    Returns (cleaned_text, metadata_dict).
    """
    doc = fitz.open(pdf_path)
    num_pages = len(doc)
    raw_pages: list[list[str]] = []

    for page in doc:
        # sort=True preserves natural reading order across multi-column layouts
        text = page.get_text("text", sort=True)
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        raw_pages.append(lines)

    doc.close()

    # Detect repeated headers/footers (lines appearing on > 40% of pages)
    line_freq: Counter[str] = Counter()
    for lines in raw_pages:
        for line in set(lines[:3] + lines[-3:]):
            if len(line) < 120:
                line_freq[line] += 1

    repeated_noise = {
        line for line, count in line_freq.items()
        if num_pages >= 3 and count / num_pages > 0.4
    }

    cleaned_pages: list[str] = []
    page_num_pattern = re.compile(r"^(page\s*\d+(\s*of\s*\d+)?|\d+\s*/\s*\d+|\d+)$", re.I)

    for lines in raw_pages:
        kept = []
        for line in lines:
            if line in repeated_noise:
                continue
            if page_num_pattern.match(line):
                continue
            kept.append(line)
        cleaned_pages.append("\n".join(kept))

    full_text = "\n\n".join(cleaned_pages)
    full_text = re.sub(r"\n{3,}", "\n\n", full_text).strip()

    meta = {
        "num_pages": num_pages,
        "char_count": len(full_text),
        "is_likely_scanned": num_pages >= 3 and len(full_text) < 300,
        "is_too_short_for_transcript": len(full_text) < 1500,
    }
    return full_text, meta