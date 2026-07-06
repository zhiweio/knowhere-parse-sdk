"""Vendored type definitions from knowhere-python-sdk v0.4.0.

Re-exports all public pydantic models and the ParseResult class so that
``knowhere_parse`` produces artifacts type-compatible with the official
Knowhere API SDK.
"""

from knowhere_parse.types.result import (
    BaseChunk,
    Checksum,
    Chunk,
    ChunkMetadata,
    DocNav,
    DocNavResourceItem,
    DocNavResources,
    DocNavSection,
    FileIndex,
    ImageChunk,
    ImageFileInfo,
    Manifest,
    PageChunk,
    ParseResult,
    ProcessingCost,
    ProcessingMetadata,
    ProcessingTiming,
    SlimChunk,
    Statistics,
    TableChunk,
    TableFileInfo,
    TextChunk,
)

__all__ = [
    "BaseChunk",
    "Chunk",
    "ChunkMetadata",
    "Checksum",
    "DocNav",
    "DocNavResourceItem",
    "DocNavResources",
    "DocNavSection",
    "FileIndex",
    "ImageChunk",
    "ImageFileInfo",
    "Manifest",
    "PageChunk",
    "ParseResult",
    "ProcessingCost",
    "ProcessingMetadata",
    "ProcessingTiming",
    "SlimChunk",
    "Statistics",
    "TableChunk",
    "TableFileInfo",
    "TextChunk",
]
