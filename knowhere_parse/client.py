"""KnowhereParser — the main SDK client for document parsing."""

from __future__ import annotations

import os
import tempfile
import uuid
from pathlib import Path

import httpx
from loguru import logger

from knowhere_parse.config import ParserConfig
from knowhere_parse.exceptions import ParseError
from knowhere_parse.local_redis import local_redis_scope
from knowhere_parse.options import ParseOptions
from knowhere_parse.pipeline import (
    build_and_write_outputs,
    enrich_navigation,
    run_parse,
    write_zip_package,
)
from knowhere_parse.result_parser import parseResultZip
from knowhere_parse.runtime import bootstrap_runtime, cleanup_trackers
from knowhere_parse.types.result import ParseResult

_URL_SCHEMES = ("http://", "https://")


def _is_url(source: str) -> bool:
    return source.startswith(_URL_SCHEMES)


def _filename_from_url(url: str, content_disposition: str | None) -> str:
    """Derive a filename from Content-Disposition or the URL path."""
    if content_disposition:
        # Parse ``attachment; filename="report.pdf"`` (best-effort).
        marker = "filename="
        if marker in content_disposition:
            name_part = content_disposition.split(marker, 1)[1].strip().strip('"')
            if name_part:
                return os.path.basename(name_part)
    parsed = httpx.URL(url)
    name = os.path.basename(parsed.path or "")
    if not name:
        name = "downloaded_document"
    # If the URL has no extension, fall back to a generic name with no ext
    # — the parser will reject it with a clear ParseError.
    return name


def _download_url(url: str, dest_dir: str) -> str:
    """Download *url* into *dest_dir* and return the local file path."""
    try:
        with httpx.stream(
            "GET",
            url,
            headers={"User-Agent": "knowhere-parse-sdk/0.1.0"},
            follow_redirects=True,
            timeout=httpx.Timeout(60.0, read=None),
        ) as resp:
            if resp.status_code != 200:
                raise ParseError(f"Download failed: HTTP {resp.status_code} for {url}")
            content_disposition = resp.headers.get("Content-Disposition")
            filename = _filename_from_url(url, content_disposition)
            dest_path = os.path.join(dest_dir, filename)
            with open(dest_path, "wb") as out_file:
                for chunk in resp.iter_bytes(chunk_size=64 * 1024):
                    out_file.write(chunk)
            return dest_path
    except ParseError:
        raise
    except httpx.HTTPError as exc:
        raise ParseError(f"Failed to download {url}: {exc}") from exc


class KnowhereParser:
    """Parse multi-format documents into semantic structured data.

    Wraps the Knowhere worker parser pipeline so callers can parse a local
    file or a URL into chunks, a navigation tree, and a manifest with a
    single call, without launching the API server, Celery worker, database,
    Redis, or S3.

    External runtime dependencies:
      - MinerU HTTP API (PDF parsing) — configure via
        ``ParserConfig.mineru_api_keys`` or the ``MINERU_API_KEYS`` env var.
      - One OpenAI-compatible LLM provider (summaries, heading hierarchy,
        image description) — configure via ``ParserConfig.llm_api_key`` or
        ``DS_KEY``/``GPT_API_KEY``/``GLM_API_KEY``/``ALI_API_KEYS`` env vars.

    Usage:
        parser = KnowhereParser(ParserConfig(mineru_api_keys="...", llm_api_key="..."))
        result = parser.parse("report.pdf")
        # or from a URL:
        result = parser.parse("https://example.com/report.pdf")
        print(len(result.chunks), result.statistics.total_chunks)
    """

    def __init__(self, config: ParserConfig | None = None) -> None:
        bootstrap_runtime(config)
        # validate_runtime() is intentionally NOT called here so that env-driven
        # configs and test mocks work. Callers parsing PDFs should ensure
        # MINERU_API_KEYS is set.

    def parse(
        self,
        file_path: str,
        output_dir: str | None = None,
        options: ParseOptions | None = None,
        generate_zip: bool = False,
        use_llm_nav_summary: bool = True,
        job_id: str | None = None,
    ) -> ParseResult:
        """Parse a document file or URL into semantic structured data.

        Args:
            file_path: Absolute/relative path to the source document, or an
                ``http(s)://`` URL. URLs are downloaded to a temp file
                under ``output_dir`` (or the default temp dir) before
                parsing. Supported extensions: ``.pdf .docx .doc .xlsx .xls
                .pptx .md .txt .html .htm .json .jpg .jpeg .png .fragment``
            output_dir: Directory where parse artifacts (``chunks.json``,
                ``doc_nav.json``, ``manifest.json``, ``images/``, ``tables/``)
                are written. Defaults to a fresh temp directory under
                ``settings.TMP_PATH``.
            options: ``ParseOptions`` controlling ``smart_title_parse``,
                ``summary_image``, ``summary_table``, ``summary_txt``, etc.
                Defaults to ``ParseOptions()``.
            generate_zip: If True, persist the ZIP file to output_dir. The
                ZIP is always generated internally to produce raw_zip
                bytes; this flag controls whether the file is kept on
                disk.
            use_llm_nav_summary: If True, enrich ``doc_nav.json`` section
                summaries with bottom-up LLM aggregation (requires an LLM
                key). Non-fatal on failure.
            job_id: Optional job identifier. Defaults to a generated
                ``"sdk_"``-prefixed UUID hex.

        Returns:
            ``ParseResult`` with manifest, chunks (typed), full_markdown,
            raw_zip, doc_nav, and save() method. Type-compatible with
            knowhere-python-sdk's ParseResult.

        Raises:
            ParseError: If the source file/URL is not reachable or the
                parser pipeline fails.
            OutputError: If writing output files fails.
        """
        from shared.core.config import settings

        if job_id is None:
            job_id = f"sdk_{uuid.uuid4().hex}"
        if output_dir is None:
            output_dir = tempfile.mkdtemp(
                prefix="knowhere_parse_", dir=settings.TMP_PATH
            )
        else:
            output_dir = os.path.abspath(output_dir)
        os.makedirs(output_dir, exist_ok=True)

        # If the source is a URL, download it into output_dir first.
        if _is_url(file_path):
            file_path = _download_url(file_path, output_dir)
            logger.info(f"Downloaded {file_path}")

        if not os.path.isfile(file_path):
            raise ParseError(f"Source file not found: {file_path}")

        file_path = os.path.abspath(file_path)
        filename = os.path.basename(file_path)
        internal_name = Path(file_path).stem
        parse_options = options or ParseOptions()

        # Compute the path segment the parser will use as the output subdirectory.
        from app.services.document_parser.orchestration.path_segment import (
            build_parser_path_segment,
        )

        segment = build_parser_path_segment(internal_name, default=filename)

        owns_trackers = True
        try:
            with local_redis_scope():
                parse_output = run_parse(
                    file_path=file_path,
                    filename=filename,
                    output_dir=output_dir,
                    internal_name=internal_name,
                    job_id=job_id,
                    options=parse_options,
                )
                if parse_output.parsed_df is None:
                    logger.warning(f"Parser returned no DataFrame for {filename}")

                semantic = build_and_write_outputs(
                    parse_output=parse_output,
                    source_file_name=filename,
                    job_id=job_id,
                )

                enrich_navigation(
                    parse_output=parse_output,
                    source_file_name=filename,
                    segment=segment,
                    use_llm=use_llm_nav_summary,
                )

                # Always generate the ZIP — parseResultZip reads it to produce
                # the typed ParseResult with image bytes and table HTML loaded.
                zip_path = write_zip_package(
                    parse_output=parse_output,
                    formatted_chunks=semantic.chunks,
                    doc_nav=semantic.doc_nav,
                    manifest=semantic.manifest,
                    job_id=job_id,
                    temp_dir=output_dir,
                )
                with open(zip_path, "rb") as zip_file:
                    zip_bytes = zip_file.read()
                result = parseResultZip(zip_bytes, verify_checksum=False)
                if not generate_zip:
                    os.remove(zip_path)
                return result
        finally:
            if owns_trackers:
                cleanup_trackers()
