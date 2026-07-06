"""Tests for ``knowhere_parse.pipeline`` (build_chunks, run_parse).

These tests avoid real parser work by monkeypatching the worker module that
``run_parse`` lazily imports.
"""

from __future__ import annotations

from types import SimpleNamespace

import pandas as pd

import knowhere_parse.pipeline as pipeline_module
from knowhere_parse.options import ParseOptions


def _build_parser_df() -> pd.DataFrame:
    """Build a small DataFrame matching the parser output schema."""
    return pd.DataFrame(
        [
            {
                "content": "first chunk of text content",
                "path": "sample.md/Header",
                "type": "text",
                "length": 27,
                "keywords": "header,content",
                "summary": "first chunk",
                "know_id": "chunk-1",
                "tokens": "header,content",
                "connectto": "",
                "addtime": "2026-07-06 00:00:00",
                "page_nums": "1",
            },
            {
                "content": "[images/image-1.png]",
                "path": "sample.md/Header/image-1.png",
                "type": "image",
                "length": 21,
                "keywords": "",
                "summary": "image-1",
                "know_id": "chunk-2",
                "tokens": "",
                "connectto": "",
                "addtime": "2026-07-06 00:00:00",
                "page_nums": "1",
            },
        ]
    )


def test_build_chunks_returns_empty_for_none_df() -> None:
    """``parsed_df is None`` must short-circuit to an empty chunk list."""
    parse_output = SimpleNamespace(output_dir="/tmp", parsed_df=None)
    assert pipeline_module.build_chunks(parse_output) == []


def test_build_chunks_converts_dataframe() -> None:
    """``build_chunks`` converts each DataFrame row into a chunk dict with the
    canonical keys (``chunk_id``, ``type``, ``content``, ``path``,
    ``metadata``, ``order``).
    """
    parse_output = SimpleNamespace(output_dir="/tmp", parsed_df=_build_parser_df())
    chunks = pipeline_module.build_chunks(parse_output)

    assert len(chunks) == 2
    expected_keys = {"chunk_id", "type", "content", "path", "metadata", "order"}
    for chunk in chunks:
        assert expected_keys.issubset(chunk.keys()), (
            f"Chunk missing expected keys: {set(chunk.keys())} vs {expected_keys}"
        )
    assert chunks[0]["type"] == "text"
    assert chunks[1]["type"] == "image"
    assert chunks[0]["order"] == 0
    assert chunks[1]["order"] == 1


def test_run_parse_calls_checkerboard(monkeypatch, tmp_path) -> None:
    """``run_parse`` forwards its args to ``checkerboard_parse_output`` and
    returns that function's result.

    ``run_parse`` does a lazy import of
    ``app.services.document_parser.parse_service.checkerboard_parse_output``
    INSIDE the function body, so the monkeypatch must target the attribute on
    the source module, not on ``knowhere_parse.pipeline``.
    """
    captured: dict = {}

    def fake_checkerboard(
        *,
        file_full_path: str,
        filename: str,
        output_dir: str,
        internal_output_filename: str,
        job_id: str | None,
        **kwargs,
    ):
        captured["file_full_path"] = file_full_path
        captured["filename"] = filename
        captured["output_dir"] = output_dir
        captured["internal_output_filename"] = internal_output_filename
        captured["job_id"] = job_id
        captured["kwargs"] = kwargs
        # Return a fake ParseOutput-shaped object so callers downstream can
        # introspect it without running real parser logic.
        return SimpleNamespace(
            output_dir=str(tmp_path),
            parsed_df=_build_parser_df(),
        )

    import app.services.document_parser.parse_service as parse_service

    monkeypatch.setattr(parse_service, "checkerboard_parse_output", fake_checkerboard)

    options = ParseOptions(summary_image=False, doc_type="md")
    result = pipeline_module.run_parse(
        file_path="/data/sample.md",
        filename="sample.md",
        output_dir=str(tmp_path),
        internal_name="sample",
        job_id="job_test",
        options=options,
    )

    assert captured["file_full_path"] == "/data/sample.md"
    assert captured["filename"] == "sample.md"
    assert captured["output_dir"] == str(tmp_path)
    assert captured["internal_output_filename"] == "sample"
    assert captured["job_id"] == "job_test"
    # Every ParseOptions field should be forwarded as kwargs.
    assert captured["kwargs"] == options.to_kwargs()
    # The return value is the fake ParseOutput we returned.
    assert result.output_dir == str(tmp_path)
    assert result.parsed_df is not None
