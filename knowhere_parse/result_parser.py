# Vendored from knowhere-python-sdk v0.4.0 — keep in sync with upstream.
# Source: https://github.com/Ontos-AI/knowhere-python-sdk/blob/main/src/knowhere/lib/result_parser.py
"""Parse a Knowhere result ZIP archive into a ``ParseResult``."""

from __future__ import annotations

import hashlib
import io
import json
import os
import zipfile
from typing import Any

from knowhere_parse.exceptions import ChecksumError, KnowhereParseError
from knowhere_parse.types.result import (
    Chunk,
    DocNav,
    ImageChunk,
    Manifest,
    PageChunk,
    ParseResult,
    SlimChunk,
    TableChunk,
    TextChunk,
)


def _verifyChecksum(
    data: bytes,
    expected: str,
) -> None:
    """Raise ``ChecksumError`` if the SHA-256 of *data* does not match."""
    actual: str = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise ChecksumError(f"Checksum mismatch: expected {expected}, got {actual}")


def _safeZipPath(member_name: str, target_dir: str) -> str:
    """Validate that a ZIP member path does not escape *target_dir* (Zip Slip)."""
    abs_path: str = os.path.normpath(os.path.join(target_dir, member_name))
    if not abs_path.startswith(os.path.normpath(target_dir)):
        raise KnowhereParseError(
            f"Zip Slip detected: '{member_name}' escapes target directory."
        )
    return abs_path


def _readZipText(zf: zipfile.ZipFile, path: str) -> str | None:
    """Read a text file from the ZIP, returning ``None`` if missing."""
    try:
        return zf.read(path).decode("utf-8")
    except KeyError:
        return None


def _readZipBytes(zf: zipfile.ZipFile, path: str) -> bytes | None:
    """Read raw bytes from the ZIP, returning ``None`` if missing."""
    try:
        return zf.read(path)
    except KeyError:
        return None


def _extractFilePath(raw: dict[str, Any]) -> str | None:
    """Extract file_path from a chunk dict, checking multiple locations.

    The server may place ``file_path`` at the top level of the chunk or
    inside a nested ``metadata`` dict. As a last resort the ``path``
    field is used, which typically stores the same value for image and
    table chunks produced by the current pipeline.
    """
    file_path: str | None = raw.get("file_path")
    if file_path:
        return file_path
    metadata: dict[str, Any] = raw.get("metadata", {})
    if isinstance(metadata, dict):
        meta_file_path: str | None = metadata.get("file_path")
        if meta_file_path:
            return meta_file_path
    fallback: str | None = raw.get("path")
    return fallback


def _extractContentSource(
    raw: dict[str, Any],
    default: str | None = None,
) -> str | None:
    """Return the chunk content source from snake_case or camelCase payloads."""
    raw_content_source: Any = raw.get("content_source", raw.get("contentSource"))
    if isinstance(raw_content_source, str) and raw_content_source:
        return raw_content_source
    return default


def _extractPageContent(raw: dict[str, Any]) -> str:
    """Return page display content, preferring explicit content then summary."""
    raw_content: Any = raw.get("content")
    if isinstance(raw_content, str) and raw_content:
        return raw_content
    metadata: Any = raw.get("metadata", {})
    if isinstance(metadata, dict):
        raw_summary: Any = metadata.get("summary")
        if isinstance(raw_summary, str):
            return raw_summary
    return ""


def _buildChunks(
    raw_chunks: list[dict[str, Any]],
    zf: zipfile.ZipFile,
) -> list[Chunk]:
    """Construct typed chunk objects, loading image bytes and table HTML."""
    chunks: list[Chunk] = []
    for raw in raw_chunks:
        chunk_type: str = raw.get("type", "text")
        chunk: Chunk
        if chunk_type == "page":
            chunk = PageChunk(
                chunk_id=raw.get("chunk_id", ""),
                type="page",
                content_source=_extractContentSource(raw, "summary"),
                content=_extractPageContent(raw),
                path=raw.get("path"),
                metadata=raw.get("metadata", {}),
            )
        elif chunk_type == "image":
            image_data: bytes = b""
            file_path: str | None = _extractFilePath(raw)
            if file_path:
                image_data = _readZipBytes(zf, file_path) or b""
            chunk = ImageChunk(
                chunk_id=raw.get("chunk_id", ""),
                type="image",
                content_source=_extractContentSource(raw),
                content=raw.get("content", ""),
                path=raw.get("path"),
                file_path=file_path,
                data=image_data,
                metadata=raw.get("metadata", {}),
            )
        elif chunk_type == "table":
            table_html: str = ""
            file_path = _extractFilePath(raw)
            if file_path:
                table_html = _readZipText(zf, file_path) or ""
            chunk = TableChunk(
                chunk_id=raw.get("chunk_id", ""),
                type="table",
                content_source=_extractContentSource(raw),
                content=raw.get("content", ""),
                path=raw.get("path"),
                file_path=file_path,
                html=table_html,
                metadata=raw.get("metadata", {}),
            )
        else:
            chunk = TextChunk(
                chunk_id=raw.get("chunk_id", ""),
                type="text",
                content_source=_extractContentSource(raw, "content"),
                content=raw.get("content", ""),
                path=raw.get("path"),
                metadata=raw.get("metadata", {}),
            )
        chunks.append(chunk)
    return chunks


def parseResultZip(
    zip_bytes: bytes,
    verify_checksum: bool = True,
    expected_checksum: str | None = None,
) -> ParseResult:
    """Parse a Knowhere result ZIP archive into a ``ParseResult``.

    Args:
        zip_bytes: Raw bytes of the ZIP archive.
        verify_checksum: Whether to verify the SHA-256 checksum from the manifest.
        expected_checksum: Optional externally-provided checksum to verify against.

    Returns:
        A fully populated ``ParseResult`` with all chunks eagerly loaded.
    """
    zf: zipfile.ZipFile = zipfile.ZipFile(io.BytesIO(zip_bytes))

    # -- Manifest --
    manifest_text: str | None = _readZipText(zf, "manifest.json")
    if manifest_text is None:
        raise KnowhereParseError("Result ZIP does not contain manifest.json.")
    manifest_data: dict[str, Any] = json.loads(manifest_text)
    manifest: Manifest = Manifest.model_validate(manifest_data)

    # -- Checksum verification --
    if verify_checksum and manifest.checksum and manifest.checksum.value:
        _verifyChecksum(zip_bytes, manifest.checksum.value)
    if expected_checksum:
        _verifyChecksum(zip_bytes, expected_checksum)

    # -- Chunks --
    chunks_text: str | None = _readZipText(zf, "chunks.json")
    parsed_chunks: Any = json.loads(chunks_text) if chunks_text else []
    # Handle both formats: raw list [...] or wrapped dict {"chunks": [...]}
    if isinstance(parsed_chunks, dict) and "chunks" in parsed_chunks:
        raw_chunks: list[dict[str, Any]] = parsed_chunks["chunks"]
    elif isinstance(parsed_chunks, list):
        raw_chunks = parsed_chunks
    else:
        raw_chunks = []
    chunks: list[Chunk] = _buildChunks(raw_chunks, zf)

    # -- Full markdown --
    full_markdown: str = _readZipText(zf, "full.md") or ""

    # -- DocNav (current worker output) --
    doc_nav_text: str | None = _readZipText(zf, "doc_nav.json")
    doc_nav: DocNav | None = (
        DocNav.model_validate(json.loads(doc_nav_text)) if doc_nav_text else None
    )

    # -- Hierarchy (legacy — current worker no longer emits this) --
    hierarchy_text: str | None = _readZipText(zf, "hierarchy.json")
    hierarchy: Any | None = json.loads(hierarchy_text) if hierarchy_text else None

    # -- Optimized sidecar files --
    chunks_slim_text: str | None = _readZipText(zf, "chunks_slim.json")
    parsed_chunks_slim: Any = json.loads(chunks_slim_text) if chunks_slim_text else None
    if isinstance(parsed_chunks_slim, dict) and "chunks" in parsed_chunks_slim:
        raw_chunks_slim: list[dict[str, Any]] = parsed_chunks_slim["chunks"]
    elif isinstance(parsed_chunks_slim, list):
        raw_chunks_slim = parsed_chunks_slim
    else:
        raw_chunks_slim = []
    chunks_slim: list[SlimChunk] | None = (
        [SlimChunk.model_validate(chunk) for chunk in raw_chunks_slim]
        if chunks_slim_text is not None
        else None
    )

    toc_hierarchies_text: str | None = _readZipText(zf, "toc_hierarchies.json")
    toc_hierarchies: Any | None = (
        json.loads(toc_hierarchies_text) if toc_hierarchies_text else None
    )

    kb_csv: str | None = _readZipText(zf, "kb.csv")
    hierarchy_view_html: str | None = _readZipText(zf, "hierarchy_view.html")

    zf.close()

    return ParseResult(
        manifest=manifest,
        chunks=chunks,
        full_markdown=full_markdown,
        raw_zip=zip_bytes,
        doc_nav=doc_nav,
        # Legacy — the current worker no longer emits these files
        chunks_slim=chunks_slim,
        hierarchy=hierarchy,
        toc_hierarchies=toc_hierarchies,
        kb_csv=kb_csv,
        hierarchy_view_html=hierarchy_view_html,
    )
