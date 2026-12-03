"""Split markdown documents into searchable pieces (chunks), one per `##` section."""

import re
from dataclasses import dataclass
from pathlib import Path

MAX_CHARS = 1200


@dataclass
class Chunk:
    doc_id: str  # e.g. "SOP-ADH-02"
    doc_title: str
    section: str
    content: str
    source: str  # file name


def chunk_markdown(text: str, source: str) -> list[Chunk]:
    title_match = re.search(r"^# (.+)$", text, re.MULTILINE)
    title = title_match.group(1).strip() if title_match else source
    id_match = re.search(r"문서번호:\s*([A-Z0-9-]+)", text)
    doc_id = id_match.group(1) if id_match else Path(source).stem
    chunks = []
    for part in re.split(r"^## ", text, flags=re.MULTILINE)[1:]:
        heading, _, body = part.partition("\n")
        body = body.strip()
        if not body:
            continue
        # very long sections are split on blank lines so each chunk stays focused
        pieces, current = [], ""
        for para in body.split("\n\n"):
            if current and len(current) + len(para) > MAX_CHARS:
                pieces.append(current)
                current = ""
            current = f"{current}\n\n{para}".strip()
        pieces.append(current)
        for piece in pieces:
            chunks.append(Chunk(doc_id, title, heading.strip(), piece, source))
    return chunks


def load_documents(folder: Path) -> list[Chunk]:
    chunks = []
    for path in sorted(folder.glob("*.md")):
        if path.name.lower() == "readme.md":
            continue
        chunks.extend(chunk_markdown(path.read_text(encoding="utf-8"), path.name))
    return chunks
