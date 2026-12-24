"""Phase 2: structure-aware Markdown chunking."""

from __future__ import annotations

from pathlib import Path

from app.rag.ingestion.chunking import chunk_approved_documents, chunk_document
from app.rag.ingestion.parse import parse_markdown_blocks
from app.rag.ingestion.registry import load_approved_documents
from app.rag.ingestion.tokenize import MAX_CHUNK_TOKENS, count_tokens
from app.schemas.rag import ApprovedDocument, DocumentFrontmatter, RegistryEntry

_DOC_ID = "ARC-TEST-001"


def _doc(tmp_path: Path, body: str, document_id: str = _DOC_ID) -> tuple[ApprovedDocument, str]:
    rel = f"data/documents/architecture/{document_id}.md"
    path = tmp_path / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (
        "---\n"
        f"document_id: {document_id}\n"
        "title: Test document\n"
        "document_type: architecture\n"
        "status: approved\n"
        "---\n\n"
        f"{body}"
    )
    path.write_text(raw, encoding="utf-8")
    fm = DocumentFrontmatter(
        document_id=document_id,
        title="Test document",
        document_type="architecture",
        status="approved",
    )
    entry = RegistryEntry(
        document_id=document_id,
        path=rel,
        document_type="architecture",
    )
    approved = ApprovedDocument(
        document_id=document_id,
        title="Test document",
        document_type="architecture",
        source_path=rel,
        absolute_path=path,
        frontmatter=fm,
        registry_entry=entry,
    )
    return approved, raw


def test_chunk_size_limits(tmp_path: Path) -> None:
    sentences = " ".join(f"Sentence number {i} is unique enough to count." for i in range(200))
    body = f"# Overflow\n\n{sentences}\n"
    doc, raw = _doc(tmp_path, body)
    chunks = chunk_document(doc, raw)
    assert chunks
    assert all(c.token_count <= MAX_CHUNK_TOKENS for c in chunks)
    assert all(c.chunk_index == i for i, c in enumerate(chunks))


def test_paragraph_and_sentence_boundaries(tmp_path: Path) -> None:
    body = "# Intro\n\nFirst sentence. Second sentence. Third sentence.\n"
    doc, raw = _doc(tmp_path, body)
    chunks = chunk_document(doc, raw)
    assert len(chunks) == 1
    assert "First sentence." in chunks[0].content
    assert "Second sentence." in chunks[0].content


def test_heading_preservation(tmp_path: Path) -> None:
    body = "# Root\n\n## Child\n\nParagraph under child.\n"
    doc, raw = _doc(tmp_path, body)
    chunks = chunk_document(doc, raw)
    assert chunks
    assert chunks[0].heading_path == ("Root", "Child")
    assert chunks[0].section_title == "Child"
    assert "# Root" in chunks[0].content
    assert "## Child" in chunks[0].content


def test_table_header_repeated_on_split(tmp_path: Path) -> None:
    rows = "\n".join(f"| cell-{i} | value-{i} extra padding words for tokens |" for i in range(80))
    body = (
        "# Tables\n\n"
        "| Header A | Header B |\n"
        "|----------|----------|\n"
        f"{rows}\n"
    )
    doc, raw = _doc(tmp_path, body)
    chunks = chunk_document(doc, raw)
    table_chunks = [c for c in chunks if "| Header A |" in c.content]
    assert len(table_chunks) >= 2
    assert all("| Header A |" in c.content for c in table_chunks)


def test_code_block_kept_then_split(tmp_path: Path) -> None:
    small = "# Code\n\n```sql\nSELECT 1;\n```\n"
    doc, raw = _doc(tmp_path, small)
    chunks = chunk_document(doc, raw)
    assert any("```sql" in c.content and "SELECT 1;" in c.content for c in chunks)

    lines = "\n".join(f"-- comment line {i} " + ("word " * 20) for i in range(80))
    big = f"# Code\n\n```sql\n{lines}\n```\n"
    doc2, raw2 = _doc(tmp_path, big, document_id="ARC-TEST-002")
    big_chunks = chunk_document(doc2, raw2)
    assert len(big_chunks) >= 2
    assert all("```" in c.content for c in big_chunks if "-- comment" in c.content)


def test_no_cross_document_chunks(tmp_path: Path) -> None:
    a, raw_a = _doc(tmp_path, "# A\n\nAlpha document only.\n", document_id="ARC-TEST-A")
    b, raw_b = _doc(tmp_path, "# B\n\nBravo document only.\n", document_id="ARC-TEST-B")
    chunks = [*chunk_document(a, raw_a), *chunk_document(b, raw_b)]
    assert {c.document_id for c in chunks} == {"ARC-TEST-A", "ARC-TEST-B"}
    assert all(
        ("Alpha" in c.content) == (c.document_id == "ARC-TEST-A")
        or "Bravo" not in c.content
        for c in chunks
    )
    assert not any("Alpha" in c.content and "Bravo" in c.content for c in chunks)


def test_no_cross_section_overlap(tmp_path: Path) -> None:
    body = "# One\n\nSection one unique token AAA.\n\n# Two\n\nSection two unique token BBB.\n"
    doc, raw = _doc(tmp_path, body)
    chunks = chunk_document(doc, raw)
    one = [c for c in chunks if c.section_title == "One"]
    two = [c for c in chunks if c.section_title == "Two"]
    assert one and two
    assert all("BBB" not in c.content for c in one)
    assert all("AAA" not in c.content for c in two)


def test_deterministic_output(tmp_path: Path) -> None:
    body = "# Same\n\nStable paragraph for hashing.\n"
    doc, raw = _doc(tmp_path, body)
    first = chunk_document(doc, raw)
    second = chunk_document(doc, raw)
    assert [c.content_hash for c in first] == [c.content_hash for c in second]
    assert first[0].embedding_input.startswith("Document: ARC-TEST-001")


def test_parse_skips_empty_blank_lines() -> None:
    raw = (
        "---\ndocument_id: X\ntitle: T\n"
        "document_type: architecture\nstatus: approved\n---\n\n# H\n\n\nPara\n"
    )
    _body, blocks = parse_markdown_blocks(raw)
    kinds = [b.kind for b in blocks]
    assert kinds == ["heading", "paragraph"]


def test_corpus_chunking_bounds() -> None:
    _snapshot, docs = load_approved_documents()
    chunks = chunk_approved_documents(docs)
    assert chunks
    ids = {c.document_id for c in chunks}
    assert ids == {d.document_id for d in docs}
    assert all(c.token_count <= MAX_CHUNK_TOKENS for c in chunks)
    assert all(c.source_start_line <= c.source_end_line for c in chunks)
    assert all("Document:" in c.embedding_input for c in chunks)
    again = chunk_approved_documents(docs)
    assert [c.content_hash for c in chunks] == [c.content_hash for c in again]
    assert count_tokens("ok") >= 1
