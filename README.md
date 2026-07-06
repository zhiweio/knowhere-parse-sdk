# Knowhere Parse SDK

<div align="center">

[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/) [![Version](https://img.shields.io/badge/version-0.1.0-green.svg)](./pyproject.toml) [![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](#license)

</div>

> Direct, in-process document-to-semantic-structured-data parsing for Python.

The Knowhere Parse SDK wraps the full Knowhere multi-format document parsing pipeline behind a single `KnowhereParser.parse()` call. Parse local files into **chunks**, a **hierarchical navigation tree**, and a **manifest** — without launching the Knowhere service.

## Highlights

- **One-call parsing** — `parser.parse("paper.pdf")` or
  `parser.parse("https://example.com/paper.pdf")` returns a populated
  `ParseResult`. Local files and URLs both supported.
- **Multi-format support** — PDF, DOCX, DOC, XLSX, XLS, PPTX, Markdown, TXT,
  HTML, JSON, and images (JPG/PNG).
- **Semantic structure** — produces `chunks.json`, `doc_nav.json`,
  `manifest.json`, `images/`, `tables/`, and `full.md` artifacts.
- **Optional ZIP packaging** — bundle all artifacts into a single
  `result_{job_id}.zip`.
- **No service stack required** — the SDK injects stub env vars for S3/DB so
  `AppConfig` materialises without real connections.
- **Lazy imports** — `import knowhere_parse` boots nothing heavy; worker /
  shared internals are loaded only when `parse()` is called.

## Type compatibility with knowhere-python-sdk

The `ParseResult` returned by `KnowhereParser.parse()` is **type-compatible** with [`knowhere-python-sdk`](https://github.com/Ontos-AI/knowhere-python-sdk)'s `ParseResult` — the same pydantic models (`Manifest`, `Statistics`, `TextChunk`, `ImageChunk`, `TableChunk`, `PageChunk`, `DocNav`), the same properties (`text_chunks`, `image_chunks`, `table_chunks`, `statistics`), and the same `save()` method.

Code written to handle results from one SDK works with the other unchanged:

```python
# knowhere-python-sdk (API)
import knowhere
client = knowhere.Knowhere(api_key="sk_...")
result = client.parse(url="https://example.com/doc.pdf")
print(result.statistics.total_chunks)  # same interface

# knowhere-parse-sdk (local)
from knowhere_parse import KnowhereParser, ParserConfig
parser = KnowhereParser(ParserConfig(mineru_api_keys="...", llm_api_key="..."))
result = parser.parse("doc.pdf")
print(result.statistics.total_chunks)  # identical interface
```

The only difference: the parse SDK's `result.namespace` and `result.document_id` are always `None` (no server-side retrieval namespace), and the parse SDK does not expose `result.output_dir` or `result.parse_output` (local-parsing-specific internals).

## External runtime dependencies

The SDK is **not** entirely self-contained — two external services are still
required at parse time:

| Dependency | Used for | Required for |
|---|---|---|
| **MinerU** HTTP API | PDF parsing | `.pdf` inputs |
| **OpenAI-compatible LLM** (DeepSeek, Qwen-VL, etc.) | Section summaries, heading hierarchy, image description | `summary_image` / `summary_table` / `summary_txt` / `use_llm_nav_summary` |

For non-PDF formats and LLM-mock mode, only the LLM provider can be omitted.

## Installation

### From PyPI (once published)

```bash
pip install knowhere-parse-sdk
```

### Direct from GitHub

```bash
pip install git+https://github.com/Ontos-AI/knowhere-parse-sdk.git
```

### Requirements

- Python **>= 3.11**
- A C toolchain (for pinned binary wheels like `pymupdf`, `lxml` — prebuilt wheels are available for most platforms)

The SDK auto-resolves `knowhere-shared` from the knowhere GitHub repo at tag `2026.06.18.1` via a PEP 508 git URL. The worker (`apps/worker`) is fetched at runtime — on first use, the SDK clones the upstream knowhere repo to `~/.cache/knowhere-parse-sdk/` and adds `apps/worker` to `sys.path`. No manual checkout of the knowhere monorepo is required.

## Development

For contributors who want to work on the SDK itself:

```bash
git clone https://github.com/Ontos-AI/knowhere-parse-sdk.git
cd knowhere-parse-sdk
pip install -e .
pip install pytest pytest-asyncio pytest-mock pytest-postgresql fakeredis[lua]
LLM_MOCK_ENABLED=true pytest
```

To run the end-to-end `.md` parse tests, the worker fixture at `apps/worker/tests/fixtures/sample.md` is used (the worker code is fetched from the knowhere repo at runtime). LLM calls are short-circuited via `LLM_MOCK_ENABLED=true`.

## Quick start

```python
from knowhere_parse import KnowhereParser, ParserConfig

parser = KnowhereParser(ParserConfig(
    mineru_api_keys="your-mineru-key",   # required for PDF
    llm_api_key="your-deepseek-key",     # required for LLM summaries
    llm_model="deepseek-v4-flash",
))

result = parser.parse("paper.pdf")
# or from a URL:
result = parser.parse("https://example.com/paper.pdf")

print(f"Chunks: {len(result.chunks)}")
print(f"Total chunks: {result.statistics.total_chunks}")
print(f"Full markdown: {result.full_markdown[:200]}")

# Access typed chunks by type
for chunk in result.text_chunks:
    print(chunk.content[:80])
    print(chunk.metadata.keywords)

# Save all artifacts to disk
result.save("./out")
```

## Configuration

Two configuration paths are supported — explicit `ParserConfig` **or**
environment variables. Explicit config is applied on the first
`KnowhereParser(config)` call; env vars are read when the shared `settings`
singleton is materialised.

### `ParserConfig` fields

| Field | Env var | Default | Purpose |
|---|---|---|---|
| `mineru_api_keys` | `MINERU_API_KEYS` | `""` | MinerU API key (PDF) |
| `mineru_url` | `MINERU_URL` | `https://mineru.net/api/v4` | MinerU base URL |
| `llm_api_key` | `DS_KEY` | `""` | LLM provider key |
| `llm_url` | `DS_URL` | `https://api.deepseek.com/v1` | LLM base URL |
| `llm_model` | `NORMOL_MODEL` | `deepseek-v4-flash` | Default LLM model |
| `hierarchy_llm_model` | `HIERARCHY_LLM_MODEL` | `""` | Heading-hierarchy model (falls back to `llm_model`) |
| `image_model` | `IMAGE_MODEL` | `qwen3.6-flash` | Vision model for image description |
| `image_model_max` | `IMAGE_MODEL_MAX` | `qwen3.6-flash` | Vision model for larger images |
| `tmp_path` | `TMP_PATH` | `<tempfile>/knowhere` | Temp working directory |
| `summary_max_concurrent` | `SUMMARY_LLM_MAX_CONCURRENT` | `8` | Concurrent LLM summary calls |
| `docx_image_summary_max_concurrent` | `DOCX_IMAGE_SUMMARY_MAX_CONCURRENT` | `4` | Concurrent DOCX image summaries |
| `llm_mock_enabled` | `LLM_MOCK_ENABLED` | `False` | Short-circuit LLM calls (testing) |

### Environment-only configuration

```python
import os
os.environ["MINERU_API_KEYS"] = "..."
os.environ["DS_KEY"] = "..."
os.environ["LLM_MOCK_ENABLED"] = "true"  # optional, for testing

from knowhere_parse import KnowhereParser
parser = KnowhereParser()  # reads env at first construction
```

### Idempotency

`bootstrap_runtime` is idempotent: the **first** `KnowhereParser(config)` call
applies the supplied config (env vars + `sys.path`); subsequent calls skip
re-applying. This matches the shared `settings` singleton semantics — once
materialised from env, it is not rebuilt. Pass a config on the first call if
you need custom credentials/URLs.

## Usage

### Parse a local file or URL

```python
# Local file
result = parser.parse("paper.pdf")

# URL — downloaded to output_dir automatically before parsing
result = parser.parse("https://example.com/paper.pdf")
```

The URL is streamed to a temp file under `output_dir` (or the default temp dir) and then parsed like a local file. The filename is derived from the `Content-Disposition` header if present, otherwise from the URL path. HTTP errors and network failures raise `ParseError`.

### Parse to a custom output directory

```python
result = parser.parse(
    "report.docx",
    output_dir="./parsed/report",
)
# Artifacts are written to ./parsed/report/<internal_name>/
```

### Generate a ZIP package

```python
result = parser.parse(
    "slides.pptx",
    output_dir="./parsed",
    generate_zip=True,
)
print(f"ZIP size: {len(result.raw_zip)} bytes")
# Or save all artifacts (including result.zip) to a directory of your choice:
result.save("./out")
```

### Custom parse options

```python
from knowhere_parse import ParseOptions

options = ParseOptions(
    smart_title_parse=True,
    summary_image=True,
    summary_table=True,
    summary_txt=True,
    doc_type="auto",         # or "pdf", "docx", "md", etc.
    add_frag_desc="",
    llm_histories=5,
    stopwords=None,
)
result = parser.parse("data.xlsx", options=options)
```

### Disable LLM navigation enrichment

```python
result = parser.parse(
    "notes.md",
    use_llm_nav_summary=False,  # skip bottom-up LLM section summaries
)
```

### Provide your own job ID

```python
result = parser.parse("file.pdf", job_id="my-custom-job-001")
```

## API reference

### `KnowhereParser`

```python
KnowhereParser(config: ParserConfig | None = None)
```

The main SDK client. Constructs the runtime (idempotent).

```python
parser.parse(
    file_path: str,
    output_dir: str | None = None,
    options: ParseOptions | None = None,
    generate_zip: bool = False,
    use_llm_nav_summary: bool = True,
    job_id: str | None = None,
) -> ParseResult
```

Parses a document file into semantic structured data.

- **`file_path`** — path to the source document. Supported extensions:
  `.pdf .docx .doc .xlsx .xls .pptx .md .txt .html .htm .json .jpg .jpeg .png
  .fragment`
- **`output_dir`** — directory where parse artifacts are written. Defaults to
  a fresh temp directory under `settings.TMP_PATH`.
- **`options`** — `ParseOptions` controlling parser behavior. Defaults to
  `ParseOptions()`.
- **`generate_zip`** — if `True`, also writes a `result_{job_id}.zip`.
- **`use_llm_nav_summary`** — if `True`, enriches `doc_nav.json` section
  summaries with bottom-up LLM aggregation. Non-fatal on failure.
- **`job_id`** — optional job identifier. Defaults to a generated
  `"sdk_"`-prefixed UUID hex.

### `ParserConfig`

Frozen dataclass — see [Configuration](#configuration).

### `ParseOptions`

Frozen dataclass mirroring the worker's `ParseOptions`:

| Field | Type | Default |
|---|---|---|
| `llm_histories` | `int` | `5` |
| `smart_title_parse` | `bool` | `True` |
| `summary_image` | `bool` | `True` |
| `summary_table` | `bool` | `True` |
| `summary_txt` | `bool` | `True` |
| `stopwords` | `list[str] \| None` | `None` |
| `doc_type` | `str` | `"auto"` |
| `add_frag_desc` | `str` | `""` |

### `ParseResult`

The result object returned by `parser.parse()`. Type-compatible with `knowhere-python-sdk`'s `ParseResult`.

**Attributes:**

| Attribute | Type | Description |
|---|---|---|
| `manifest` | `Manifest` | Parse metadata, statistics, file index, hierarchy |
| `chunks` | `List[Chunk]` | Typed chunk objects (`TextChunk`, `ImageChunk`, `TableChunk`, `PageChunk`) |
| `full_markdown` | `str` | Full markdown reconstruction of the document |
| `raw_zip` | `bytes` | Raw ZIP archive bytes (always populated) |
| `doc_nav` | `DocNav \| None` | Hierarchical navigation tree (`sections`, `resources`) |
| `namespace` | `str \| None` | Always `None` (no server-side namespace) |
| `document_id` | `str \| None` | Always `None` (no server-side document ID) |

**Properties:**

| Property | Type | Description |
|---|---|---|
| `text_chunks` | `List[TextChunk]` | Only text chunks |
| `image_chunks` | `List[ImageChunk]` | Only image chunks (with `.data` bytes and `.save()`) |
| `table_chunks` | `List[TableChunk]` | Only table chunks (with `.html` and `.save()`) |
| `page_chunks` | `List[PageChunk]` | Only page chunks |
| `job_id` | `str \| None` | Shortcut to `manifest.job_id` |
| `statistics` | `Statistics \| None` | Shortcut to `manifest.statistics` (has `.total_chunks`, `.text_chunks`, `.image_chunks`, `.table_chunks`, `.page_chunks`, `.total_pages`) |

**Methods:**

```python
result.getChunk(chunk_id: str) -> Chunk | None
```
Find a chunk by its `chunk_id`, or return `None`.

```python
result.save(directory: str | Path) -> Path
```
Save all artifacts to `directory`: `manifest.json`, `chunks.json`, `doc_nav.json`, `full.md`, `images/`, `tables/`, `result.zip`. Returns the resolved directory path.

### Chunk types

All chunk types inherit from `BaseChunk` (pydantic `BaseModel`):

| Type | Fields | Description |
|---|---|---|
| `BaseChunk` | `chunk_id`, `type`, `content_source`, `content`, `path`, `metadata: ChunkMetadata` | Base class |
| `TextChunk` | (same) + `type="text"` | Text chunk |
| `ImageChunk` | (same) + `file_path`, `data: bytes`, `format` property, `save(dir)` method | Image chunk with loaded bytes |
| `TableChunk` | (same) + `file_path`, `html: str`, `save(dir)` method | Table chunk with loaded HTML |
| `PageChunk` | (same) + `type="page"` | Page-level summary chunk |

`Chunk = Union[TextChunk, ImageChunk, TableChunk, PageChunk]`

### `Manifest`

Pydantic model with: `job_id`, `source_file_name`, `statistics: Statistics`, `files: FileIndex`, `checksum: Checksum`, `hierarchy`, `processing: ProcessingMetadata`, `version`, `data_id`, `processing_date`.

### `DocNav`

Pydantic model with: `sections: List[DocNavSection]` (each with `title`, `path`, `level`, `summary`, `chunk_count`, `children`), `resources: DocNavResources | None` (with `images`, `tables` lists).

### Exceptions

All SDK exceptions inherit from `KnowhereParseError`:

| Exception | Raised when |
|---|---|
| `KnowhereParseError` | Base class for all SDK errors |
| `ConfigError` | Configuration is missing or invalid |
| `ParseError` | Document parsing fails (file not found, pipeline error) |
| `OutputError` | Writing or packaging output fails |
| `ValidationError` | A value fails validation (e.g. path escapes directory during save) |
| `ChecksumError` | ZIP checksum verification fails |

```python
from knowhere_parse import KnowhereParser, ParseError, OutputError

try:
    result = parser.parse("missing.pdf")
except ParseError as exc:
    print(f"Parse failed: {exc}")
except OutputError as exc:
    print(f"Output write failed: {exc}")
```

## Output structure

After `parser.parse()`, the `output_dir` contains:

```
output_dir/
└── <internal_name>/            # typically Path(file_path).stem
    ├── chunks.json             # formatted chunks
    ├── doc_nav.json            # hierarchical navigation tree
    ├── manifest.json           # parse metadata + statistics + hierarchy
    ├── full.md                 # full markdown reconstruction
    ├── images/                 # extracted images
    ├── tables/                 # extracted tables
    └── result_<job_id>.zip     # only when generate_zip=True
```

## Supported formats

| Format | Extensions | Notes |
|---|---|---|
| PDF | `.pdf` | Requires MinerU API key |
| Word | `.docx`, `.doc` | |
| PowerPoint | `.pptx` | |
| Excel | `.xlsx`, `.xls` | |
| Markdown | `.md` | |
| Text | `.txt` | |
| HTML | `.html`, `.htm` | |
| JSON | `.json` | |
| Image | `.jpg`, `.jpeg`, `.png` | Requires vision LLM model |
| Fragment | `.fragment` | Pre-chunked text fragments |

## Testing

The SDK ships with 11 tests covering config, pipeline, and end-to-end `.md`
parsing.

```bash
# From the standalone repo root
LLM_MOCK_ENABLED=true pytest tests/ -v
```

To run the end-to-end `.md` parse tests, the worker fixture at
`apps/worker/tests/fixtures/sample.md` is used (the worker code is
fetched from the knowhere repo at runtime via `runtime.py`). LLM calls
are short-circuited via `LLM_MOCK_ENABLED=true` (set in
`tests/conftest.py`).

## Architecture notes

- **Lazy imports** — all worker / shared internals are imported inside
  function bodies, so `import knowhere_parse` does not trigger Redis/DB/
  Celery/S3 imports. Only when `parse()` is actually called are the heavy
  modules loaded.
- **Stub env injection** — the shared `AppConfig` declares S3/DB fields as
  required, but the SDK parser pipeline never touches them. `runtime.py`
  injects placeholder env vars (`S3_BUCKET_NAME=sdk-not-configured`,
  `DATABASE_URL=postgresql+asyncpg://sdk:sdk@localhost:5432/sdk`, etc.) so the
  settings singleton can materialise without forcing the user to configure
  services they will not use. No real DB/S3 connections are opened.
- **In-process Redis shim** — upstream worker code still calls Redis helpers
  (MinerU quota Lua scripts, optional task-status keys). During each
  ``parse()`` call, ``local_redis_scope()`` injects a ``fakeredis``-backed
  ``SyncRedisService`` via ``SyncRedisServiceFactory`` only — ``redis.Redis``
  is never patched globally, so other Redis clients in the same process are
  unaffected. ``fakeredis[lua]`` is a runtime dependency.
- **Reuses worker pipeline** — `KnowhereParser.parse()` calls
  `checkerboard_parse_output` → `dataframe_to_chunks` →
  `ZipResultSchemaBuilder` → `summary_builder.enrich_doc_nav_summaries` →
  `ZipPackageWriter`, identical to the production worker flow.
- **Git+subdirectory dependency for shared** — `knowhere-shared` is declared as a PEP 508 `git+https://github.com/Ontos-AI/knowhere.git@2026.06.18.1#subdirectory=packages/shared-python` dep, so `pip install knowhere-parse-sdk` auto-clones and builds it from the knowhere repo at the pinned tag.
- **Runtime worker cloning** — the upstream worker (`apps/worker`) is not pip-installable (`package = false`, no `[build-system]`). Instead of modifying the upstream repo, `runtime.py` makes the worker importable at runtime: it checks if `app` is already importable (local dev), falls back to the monorepo path (local dev without pip install), or clones the upstream knowhere repo to `~/.cache/knowhere-parse-sdk/knowhere-<ref>/` and adds `apps/worker` to `sys.path` (published use). No upstream modification or fork required.
- **Vendored types from knowhere-python-sdk** — the `ParseResult`, `Manifest`, `Statistics`, `TextChunk`, `ImageChunk`, `TableChunk`, `PageChunk`, `DocNav`, and `ChunkMetadata` pydantic models are vendored from `knowhere-python-sdk` v0.4.0 into `knowhere_parse/types/result.py`. The `parseResultZip()` function in `knowhere_parse/result_parser.py` is also vendored. This guarantees type compatibility without adding a runtime dependency on the API SDK. Keep vendored files in sync with upstream when upgrading.

## License

Apache License 2.0 — see [LICENSE](./LICENSE).
