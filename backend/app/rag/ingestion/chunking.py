"""Hierarchical Markdown chunking. No embeddings. No cross-document merges."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.rag.ingestion.normalize import sha256_bytes, sha256_text, split_frontmatter
from app.rag.ingestion.parse import MarkdownBlock, parse_markdown_blocks
from app.rag.ingestion.tokenize import (
    MAX_BODY_TOKENS,
    MAX_CHUNK_TOKENS,
    MIN_CHUNK_TOKENS,
    OVERLAP_TOKENS,
    TARGET_CHUNK_TOKENS,
    count_tokens,
    last_n_token_text,
)
from app.schemas.rag import ApprovedDocument, DocumentChunk

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
CHUNKING_STRATEGY = "hierarchical_markdown_v1"


@dataclass
class _Unit:
    text: str
    start_line: int
    end_line: int


def _heading_markdown(path: list[tuple[int, str]]) -> str:
    return "\n".join("#" * level + " " + title for level, title in path)


def _split_sentences(text: str) -> list[str]:
    parts = _SENTENCE_SPLIT.split(text.strip())
    return [p.strip() for p in parts if p.strip()]


def _split_table(block: MarkdownBlock) -> list[_Unit]:
    lines = block.text.split("\n")
    if len(lines) <= 3:
        return [_Unit(block.text, block.start_line, block.end_line)]
    header = lines[0]
    sep_chars = set(lines[1].replace("|", "").replace(":", "").strip()) if len(lines) > 1 else set()
    sep_idx = 1 if sep_chars and sep_chars <= {"-", " "} else None
    header_block = [header]
    rows_start = 1
    if sep_idx is not None:
        header_block.append(lines[1])
        rows_start = 2
    header_text = "\n".join(header_block)
    units: list[_Unit] = []
    current_rows: list[str] = []

    def flush(end_line: int) -> None:
        if not current_rows:
            return
        text = header_text + "\n" + "\n".join(current_rows)
        units.append(_Unit(text, block.start_line, end_line))

    for offset, row in enumerate(lines[rows_start:]):
        line_no = block.start_line + rows_start + offset
        trial_rows = [*current_rows, row]
        trial = header_text + "\n" + "\n".join(trial_rows)
        if current_rows and count_tokens(trial) > MAX_BODY_TOKENS:
            flush(line_no - 1)
            current_rows = [row]
        else:
            current_rows.append(row)
    if current_rows:
        flush(block.end_line)
    return units or [_Unit(block.text, block.start_line, block.end_line)]


def _split_code(block: MarkdownBlock) -> list[_Unit]:
    lines = block.text.split("\n")
    if count_tokens(block.text) <= MAX_BODY_TOKENS:
        return [_Unit(block.text, block.start_line, block.end_line)]
    fence_open = lines[0]
    fence_close = "```"
    inner = lines[1:]
    if inner and inner[-1].startswith("```"):
        inner = inner[:-1]
    units: list[_Unit] = []
    buf: list[str] = []

    def pack(end_line: int) -> None:
        if not buf:
            return
        text = "\n".join([fence_open, *buf, fence_close])
        units.append(_Unit(text, block.start_line, end_line))

    for offset, line in enumerate(inner):
        line_no = block.start_line + 1 + offset
        trial = "\n".join([fence_open, *buf, line, fence_close])
        if buf and count_tokens(trial) > MAX_BODY_TOKENS:
            pack(line_no - 1)
            buf = [line]
        else:
            buf.append(line)
    pack(block.end_line)
    return units or [_Unit(block.text, block.start_line, block.end_line)]


def _split_prose(block: MarkdownBlock) -> list[_Unit]:
    if count_tokens(block.text) <= MAX_BODY_TOKENS:
        return [_Unit(block.text, block.start_line, block.end_line)]
    if block.kind == "list":
        items = block.text.split("\n")
        units: list[_Unit] = []
        buf: list[str] = []
        start = block.start_line
        for offset, item in enumerate(items):
            line_no = block.start_line + offset
            trial = "\n".join([*buf, item])
            if buf and count_tokens(trial) > MAX_BODY_TOKENS:
                units.append(_Unit("\n".join(buf), start, line_no - 1))
                buf = [item]
                start = line_no
            else:
                buf.append(item)
        if buf:
            units.append(_Unit("\n".join(buf), start, block.end_line))
        return units
    sentences = _split_sentences(block.text)
    if len(sentences) <= 1:
        # hard wrap by tokens if no sentence boundary
        from app.rag.ingestion.tokenize import token_spans

        spans = token_spans(block.text)
        units = []
        for i in range(0, len(spans), MAX_BODY_TOKENS):
            start = spans[i].start()
            end_idx = min(i + MAX_BODY_TOKENS, len(spans))
            stop = spans[end_idx - 1].end()
            piece = block.text[start:stop]
            units.append(_Unit(piece, block.start_line, block.end_line))
        if not units:
            units.append(_Unit(block.text, block.start_line, block.end_line))
        return units
    units = []
    buf: list[str] = []
    for sent in sentences:
        trial = " ".join([*buf, sent])
        if buf and count_tokens(trial) > MAX_BODY_TOKENS:
            units.append(_Unit(" ".join(buf), block.start_line, block.end_line))
            buf = [sent]
        else:
            buf.append(sent)
    if buf:
        units.append(_Unit(" ".join(buf), block.start_line, block.end_line))
    return units


def _units_for_block(block: MarkdownBlock) -> list[_Unit]:
    if block.kind == "table":
        return _split_table(block)
    if block.kind == "code":
        return _split_code(block)
    return _split_prose(block)


def _section_units(blocks: list[MarkdownBlock]) -> list[tuple[list[tuple[int, str]], list[_Unit]]]:
    path: list[tuple[int, str]] = []
    current: list[_Unit] = []
    sections: list[tuple[list[tuple[int, str]], list[_Unit]]] = []

    def flush() -> None:
        nonlocal current
        if current:
            sections.append((list(path), current))
            current = []

    for block in blocks:
        if block.kind == "heading" and block.heading_level and block.heading_title:
            flush()
            while path and path[-1][0] >= block.heading_level:
                path.pop()
            path.append((block.heading_level, block.heading_title))
            continue
        current.extend(_units_for_block(block))
    flush()
    return sections


def _compose(heading: str, overlap: str, body: str) -> str:
    parts = [p for p in (heading, overlap, body) if p]
    return "\n\n".join(parts).strip() + "\n"


def _pack_section(
    heading_path: list[tuple[int, str]],
    units: list[_Unit],
) -> list[tuple[str, int, int]]:
    if not units:
        return []
    heading = _heading_markdown(heading_path)
    packed: list[tuple[str, int, int]] = []
    buf: list[str] = []
    start = units[0].start_line
    end = units[0].end_line
    overlap = ""

    def body_text() -> str:
        return "\n\n".join(buf)

    def emit() -> None:
        nonlocal overlap, buf
        if not buf:
            return
        body = body_text()
        packed.append((_compose(heading, overlap, body), start, end))
        overlap = last_n_token_text(body, OVERLAP_TOKENS)
        buf = []

    remaining = len(units)
    for unit in units:
        remaining -= 1
        trial_body = "\n\n".join([*buf, unit.text]) if buf else unit.text
        trial = _compose(heading, overlap, trial_body)
        tokens = count_tokens(trial)
        if buf and tokens > MAX_CHUNK_TOKENS:
            emit()
            start = unit.start_line
            end = unit.end_line
            buf = [unit.text]
            continue
        if not buf:
            start = unit.start_line
        buf.append(unit.text)
        end = unit.end_line
        current = count_tokens(_compose(heading, overlap, body_text()))
        if current >= TARGET_CHUNK_TOKENS and remaining:
            emit()
            start = unit.end_line
    emit()

    merged: list[tuple[str, int, int]] = []
    for text, s, e in packed:
        if (
            merged
            and count_tokens(text) < MIN_CHUNK_TOKENS
            and count_tokens(merged[-1][0] + "\n" + text) <= MAX_CHUNK_TOKENS
        ):
            prev_text, prev_s, _prev_e = merged[-1]
            merged[-1] = (prev_text.rstrip() + "\n\n" + text.lstrip(), prev_s, e)
        else:
            merged.append((text, s, e))
    return merged


def build_embedding_input(
    *,
    document_id: str,
    document_type: str,
    title: str,
    heading_path: tuple[str, ...],
    content: str,
) -> str:
    section = " > ".join(heading_path) if heading_path else title
    return (
        f"Document: {document_id}\n"
        f"Type: {document_type}\n"
        f"Title: {title}\n"
        f"Section: {section}\n"
        f"---\n"
        f"{content.rstrip()}\n"
    )


def chunk_document(document: ApprovedDocument, raw: str) -> list[DocumentChunk]:
    source_hash = sha256_bytes(raw.encode("utf-8"))
    _fm, body, _start = split_frontmatter(raw.replace("\r\n", "\n").replace("\r", "\n"))
    from app.rag.ingestion.normalize import normalize_body

    normalized = normalize_body(body)
    normalized_hash = sha256_text(normalized)
    _norm_body, blocks = parse_markdown_blocks(raw)
    sections = _section_units(blocks)
    chunks: list[DocumentChunk] = []
    index = 0
    for path, units in sections:
        titles = tuple(title for _lvl, title in path)
        packed = _pack_section(path, units)
        for text, start, end in packed:
            if not text.strip():
                continue
            heading_path = titles
            section_title = titles[-1] if titles else document.title
            embedding_input = build_embedding_input(
                document_id=document.document_id,
                document_type=document.document_type,
                title=document.title,
                heading_path=heading_path,
                content=text,
            )
            chunks.append(
                DocumentChunk(
                    document_id=document.document_id,
                    document_type=document.document_type,
                    title=document.title,
                    source_path=document.source_path,
                    service=document.service,
                    environment=document.environment,
                    chunk_index=index,
                    content=text,
                    embedding_input=embedding_input,
                    token_count=count_tokens(text),
                    embedding_input_token_count=count_tokens(embedding_input),
                    section_title=section_title,
                    heading_path=heading_path,
                    source_start_line=start,
                    source_end_line=end,
                    content_hash=sha256_text(text),
                    source_hash=source_hash,
                    normalized_content_hash=normalized_hash,
                    chunking_strategy=CHUNKING_STRATEGY,
                )
            )
            index += 1
    return chunks


def chunk_approved_documents(
    documents: tuple[ApprovedDocument, ...],
) -> list[DocumentChunk]:
    all_chunks: list[DocumentChunk] = []
    for document in documents:
        raw = document.absolute_path.read_text(encoding="utf-8")
        all_chunks.extend(chunk_document(document, raw))
    return all_chunks
