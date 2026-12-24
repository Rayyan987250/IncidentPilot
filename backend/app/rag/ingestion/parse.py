"""Structure-aware Markdown block parse with source line numbers."""

from __future__ import annotations

from dataclasses import dataclass

from app.rag.ingestion.normalize import normalize_body, split_frontmatter


@dataclass(frozen=True)
class MarkdownBlock:
    kind: str
    text: str
    start_line: int
    end_line: int
    heading_level: int | None = None
    heading_title: str | None = None


def _heading(line: str) -> tuple[int, str] | None:
    if not line.startswith("#"):
        return None
    i = 0
    while i < len(line) and line[i] == "#":
        i += 1
    if i == 0 or i > 6 or i >= len(line) or line[i] != " ":
        return None
    title = line[i + 1 :].strip()
    if not title:
        return None
    return i, title


def parse_markdown_blocks(raw: str) -> tuple[str, list[MarkdownBlock]]:
    _fm, body, body_start = split_frontmatter(raw.replace("\r\n", "\n").replace("\r", "\n"))
    body = normalize_body(body)
    if not body.strip():
        return body, []

    lines = body.split("\n")
    blocks: list[MarkdownBlock] = []
    i = 0
    n = len(lines)

    def lineno(idx: int) -> int:
        return body_start + idx

    while i < n:
        line = lines[i]
        if not line.strip():
            i += 1
            continue

        heading = _heading(line)
        if heading:
            level, title = heading
            blocks.append(
                MarkdownBlock(
                    kind="heading",
                    text=line,
                    start_line=lineno(i),
                    end_line=lineno(i),
                    heading_level=level,
                    heading_title=title,
                )
            )
            i += 1
            continue

        if line.startswith("```"):
            start = i
            i += 1
            while i < n and not lines[i].startswith("```"):
                i += 1
            if i < n:
                i += 1
            chunk = "\n".join(lines[start:i])
            blocks.append(
                MarkdownBlock(
                    kind="code",
                    text=chunk,
                    start_line=lineno(start),
                    end_line=lineno(i - 1),
                )
            )
            continue

        if line.startswith("|"):
            start = i
            i += 1
            while i < n and lines[i].startswith("|"):
                i += 1
            chunk = "\n".join(lines[start:i])
            blocks.append(
                MarkdownBlock(
                    kind="table",
                    text=chunk,
                    start_line=lineno(start),
                    end_line=lineno(i - 1),
                )
            )
            continue

        if re_list_item(line):
            start = i
            i += 1
            while i < n and (re_list_item(lines[i]) or _is_list_continuation(lines[i])):
                i += 1
            chunk = "\n".join(lines[start:i])
            blocks.append(
                MarkdownBlock(
                    kind="list",
                    text=chunk,
                    start_line=lineno(start),
                    end_line=lineno(i - 1),
                )
            )
            continue

        start = i
        i += 1
        while i < n and lines[i].strip() and not _starts_atomic(lines[i]):
            i += 1
        chunk = "\n".join(lines[start:i])
        blocks.append(
            MarkdownBlock(
                kind="paragraph",
                text=chunk,
                start_line=lineno(start),
                end_line=lineno(i - 1),
            )
        )

    return body, blocks


def re_list_item(line: str) -> bool:
    stripped = line.lstrip()
    if stripped.startswith(("- ", "* ", "+ ")):
        return True
    if len(stripped) >= 3 and stripped[0].isdigit():
        j = 1
        while j < len(stripped) and stripped[j].isdigit():
            j += 1
        return j < len(stripped) - 1 and stripped[j] == "." and stripped[j + 1] == " "
    return False


def _is_list_continuation(line: str) -> bool:
    return bool(line) and line.startswith((" ", "\t")) and line.strip()


def _starts_atomic(line: str) -> bool:
    return bool(
        _heading(line) or line.startswith("```") or line.startswith("|") or re_list_item(line)
    )
