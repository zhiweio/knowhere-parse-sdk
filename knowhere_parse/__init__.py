"""Knowhere Parse SDK — direct document-to-semantic-structured-data parsing.

Encapsulates the full Knowhere multi-format document parsing pipeline behind a
single ``KnowhereParser.parse()`` call. Requires only the MinerU service and an
OpenAI-compatible LLM provider as external runtime dependencies; no database,
external Redis server, Celery, S3, or API server needed. During each
``parse()`` call an in-process ``fakeredis`` shim satisfies upstream worker
Redis call sites (MinerU quota) via ``SyncRedisServiceFactory`` only.

The ``ParseResult`` returned by ``parse()`` is type-compatible with
``knowhere-python-sdk``'s ``ParseResult`` — the same pydantic models
(``Manifest``, ``Statistics``, ``TextChunk``, ``ImageChunk``, ``TableChunk``,
``PageChunk``, ``DocNav``), properties (``text_chunks``, ``image_chunks``,
``table_chunks``, ``statistics``), and ``save()`` method. Code written against
one SDK works with the other.

Quick start:
    from knowhere_parse import KnowhereParser, ParserConfig
    parser = KnowhereParser(ParserConfig(mineru_api_keys="...", llm_api_key="..."))
    result = parser.parse("document.pdf")
    print(result.statistics.total_chunks)
    print(result.full_markdown[:200])
    for chunk in result.text_chunks:
        print(chunk.content[:80])
"""

from knowhere_parse.client import KnowhereParser
from knowhere_parse.config import ParserConfig
from knowhere_parse.exceptions import (
    ChecksumError,
    ConfigError,
    KnowhereParseError,
    OutputError,
    ParseError,
    ValidationError,
)
from knowhere_parse.options import ParseOptions
from knowhere_parse.types.result import (
    BaseChunk,
    Chunk,
    ChunkMetadata,
    DocNav,
    DocNavSection,
    ImageChunk,
    Manifest,
    PageChunk,
    ParseResult,
    Statistics,
    TableChunk,
    TextChunk,
)

__version__ = "0.1.0"

__all__ = [
    # Client
    "KnowhereParser",
    "ParserConfig",
    "ParseOptions",
    # Result types (compatible with knowhere-python-sdk)
    "ParseResult",
    "Manifest",
    "Statistics",
    "BaseChunk",
    "Chunk",
    "TextChunk",
    "ImageChunk",
    "TableChunk",
    "PageChunk",
    "ChunkMetadata",
    "DocNav",
    "DocNavSection",
    # Exceptions
    "KnowhereParseError",
    "ConfigError",
    "ParseError",
    "OutputError",
    "ValidationError",
    "ChecksumError",
    # Version
    "__version__",
]
