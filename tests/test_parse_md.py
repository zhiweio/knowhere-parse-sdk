"""End-to-end tests for ``KnowhereParser.parse`` against ``sample.md``.

These tests rely on ``LLM_MOCK_ENABLED=true`` (set in ``conftest.py``) so the
parser short-circuits LLM calls and produces deterministic output.
"""

from __future__ import annotations

import os

import pytest

from knowhere_parse import (
    BaseChunk,
    DocNav,
    Manifest,
    ParseResult,
    Statistics,
    TextChunk,
)
from knowhere_parse.exceptions import ParseError


def test_parse_sample_md(parser, sample_md_path, tmp_path) -> None:
    """Parsing ``sample.md`` returns a typed ``ParseResult`` with chunks,
    doc_nav, manifest, statistics, full_markdown, and raw_zip."""
    result = parser.parse(sample_md_path, output_dir=str(tmp_path))

    assert isinstance(result, ParseResult)

    # chunks: list of typed chunks (pydantic BaseChunk subclasses)
    assert isinstance(result.chunks, list) and len(result.chunks) >= 1
    assert isinstance(result.chunks[0], BaseChunk)
    for chunk in result.chunks:
        assert hasattr(chunk, "chunk_id")
        assert hasattr(chunk, "type")

    # text_chunks convenience property works and yields TextChunk instances
    assert isinstance(result.text_chunks, list)
    if result.text_chunks:
        assert isinstance(result.text_chunks[0], TextChunk)

    # doc_nav: typed DocNav (or None)
    assert isinstance(result.doc_nav, DocNav)
    assert isinstance(result.doc_nav.sections, list)
    assert len(result.doc_nav.sections) >= 1

    # manifest: typed Manifest
    assert isinstance(result.manifest, Manifest)
    assert result.manifest.source_file_name is not None
    assert result.manifest.job_id is not None
    assert result.manifest.job_id.startswith("sdk_")

    # statistics: typed Statistics (shortcut property -> manifest.statistics)
    assert isinstance(result.statistics, Statistics)
    assert result.statistics.total_chunks is not None
    assert result.statistics.total_chunks >= 1

    # full_markdown: top-level str attribute (may be empty for markdown inputs,
    # which don't produce a separate full.md — the source IS the markdown)
    assert isinstance(result.full_markdown, str)

    # raw_zip: ZIP archive bytes
    assert isinstance(result.raw_zip, bytes) and len(result.raw_zip) > 0


def test_parse_sample_md_with_zip(parser, sample_md_path, tmp_path) -> None:
    """``generate_zip=True`` keeps the ZIP on disk; ``raw_zip`` is always
    populated with the ZIP archive bytes regardless of the flag."""
    result = parser.parse(
        sample_md_path,
        output_dir=str(tmp_path / "out"),
        generate_zip=True,
    )
    assert isinstance(result.raw_zip, bytes)
    assert len(result.raw_zip) > 0


def test_parse_missing_file_raises(parser) -> None:
    """A non-existent source file raises ``ParseError``."""
    with pytest.raises(ParseError):
        parser.parse("/nonexistent/file.pdf")


def test_parse_result_save(parser, sample_md_path, tmp_path) -> None:
    """``save()`` writes ``manifest.json``, ``chunks.json``, ``full.md``, and
    ``result.zip`` to the target directory and returns its resolved path."""
    result = parser.parse(sample_md_path, output_dir=str(tmp_path / "parse"))
    target = tmp_path / "copy"
    saved_path = result.save(target)
    assert os.path.isfile(saved_path / "manifest.json")
    assert os.path.isfile(saved_path / "chunks.json")
    assert os.path.isfile(saved_path / "full.md")
    assert os.path.isfile(saved_path / "result.zip")
