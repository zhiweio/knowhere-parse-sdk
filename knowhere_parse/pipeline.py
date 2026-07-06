"""Pipeline bridge between the SDK and the worker parser internals.

All imports of worker/shared internals are lazy (inside function bodies) so
that ``import knowhere_parse.pipeline`` alone does not trigger Redis/DB/
Celery/S3 imports. Only when a function is actually called are the heavy
modules loaded.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

from loguru import logger

from knowhere_parse.exceptions import OutputError, ParseError
from knowhere_parse.options import ParseOptions


@dataclass(frozen=True)
class SemanticOutputs:
    """Result of building and writing semantic outputs for a parsed document.

    Attributes:
        chunks: Formatted chunk payloads (text/image/table) with resolved
            ``file_path`` references, as written to ``chunks.json``.
        doc_nav: Hierarchical navigation tree (``doc_nav.json`` schema).
        manifest: Parse metadata, statistics, and hierarchy tree
            (``manifest.json`` schema).
        statistics: Chunk counts by type.
    """

    chunks: list[dict]
    doc_nav: dict
    manifest: dict
    statistics: dict


def run_parse(
    file_path: str,
    filename: str,
    output_dir: str,
    internal_name: str,
    job_id: str,
    options: ParseOptions,
) -> Any:
    """Run the worker parser pipeline on a single file.

    Args:
        file_path: Absolute path to the source document on disk.
        filename: Original filename (e.g. ``"report.pdf"``).
        output_dir: Parent directory under which the parser creates its
            per-file subdirectory.
        internal_name: Internal stem used to derive the output subdirectory
            name (typically ``Path(file_path).stem``).
        job_id: Job identifier forwarded to the parser.
        options: ``ParseOptions`` controlling parser behavior.

    Returns:
        The ``ParseOutput`` (a.k.a. ``ParsePipelineResult``) frozen dataclass
        with ``output_dir`` and ``parsed_df`` fields.

    Raises:
        ParseError: If the parser pipeline raises any exception.
    """
    from app.services.document_parser.parse_service import checkerboard_parse_output

    try:
        return checkerboard_parse_output(
            file_full_path=file_path,
            filename=filename,
            output_dir=output_dir,
            internal_output_filename=internal_name,
            job_id=job_id,
            **options.to_kwargs(),
        )
    except ParseError:
        raise
    except Exception as exc:
        raise ParseError(
            f"Parser pipeline failed for {filename}: {exc}"
        ) from exc


def build_chunks(parse_output: Any) -> list[dict]:
    """Convert the parser DataFrame into canonical chunk payloads.

    Args:
        parse_output: The ``ParseOutput`` returned by :func:`run_parse`.

    Returns:
        List of chunk dicts (the raw, unformatted chunks). Returns ``[]`` if
        ``parse_output.parsed_df`` is ``None``.
    """
    from shared.services.chunks.dataframe_chunk_converter import dataframe_to_chunks

    if parse_output.parsed_df is None:
        return []
    return dataframe_to_chunks(parse_output.parsed_df)


def build_and_write_outputs(
    parse_output: Any,
    source_file_name: str,
    job_id: str,
) -> SemanticOutputs:
    """Build semantic outputs (chunks/doc_nav/manifest/statistics) and write
    them to ``parse_output.output_dir``.

    Internally calls :func:`build_chunks` to get the raw chunks, then formats
    them via ``ZipResultSchemaBuilder.format_chunks`` (resolving image/table
    ``file_path`` references against the resources collected from the output
    directory). Writes ``chunks.json``, ``doc_nav.json``, and ``manifest.json``
    to ``parse_output.output_dir``.

    Args:
        parse_output: The ``ParseOutput`` returned by :func:`run_parse`.
        source_file_name: Original filename of the parsed document.
        job_id: Job identifier embedded in the manifest.

    Returns:
        ``SemanticOutputs`` holding the formatted chunks, doc_nav, manifest,
        and statistics.

    Raises:
        OutputError: If writing any of the JSON output files fails.
    """
    from shared.services.storage.zip_result_schema import ZipResultSchemaBuilder
    from shared.services.storage.zip_result_resources import ZipResourceCollector

    raw_chunks = build_chunks(parse_output)
    add_dir = parse_output.output_dir

    collector = ZipResourceCollector()
    resources = collector.collect(chunks=raw_chunks, add_dir=add_dir)

    schema = ZipResultSchemaBuilder()
    formatted_chunks = schema.format_chunks(
        raw_chunks,
        resources.image_files_map,
        resources.table_files_map,
    )
    statistics = schema.calculate_statistics(formatted_chunks)
    doc_nav = schema.build_doc_nav(formatted_chunks, source_file_name)
    hierarchy = schema.build_hierarchy_dict(doc_nav.get("sections", []))
    job_metadata: dict[str, Any] = {"stages": {}}
    manifest = schema.generate_manifest(
        job_id=job_id,
        data_id=None,
        source_file_name=source_file_name,
        statistics=statistics,
        job_metadata=job_metadata,
        hierarchy=hierarchy,
    )

    _write_json(
        os.path.join(add_dir, "chunks.json"),
        {"chunks": formatted_chunks},
    )
    _write_json(os.path.join(add_dir, "doc_nav.json"), doc_nav)
    _write_json(os.path.join(add_dir, "manifest.json"), manifest)

    return SemanticOutputs(
        chunks=formatted_chunks,
        doc_nav=doc_nav,
        manifest=manifest,
        statistics=statistics,
    )


def enrich_navigation(
    parse_output: Any,
    source_file_name: str,
    segment: str,
    use_llm: bool,
) -> str:
    """Enrich ``doc_nav.json`` with bottom-up LLM section summaries.

    Wraps the worker's ``summary_builder`` enrichment flow. Non-fatal: any
    failure is logged at WARNING level and an empty string is returned.

    Args:
        parse_output: The ``ParseOutput`` returned by :func:`run_parse`.
        source_file_name: Original filename of the parsed document.
        segment: Path segment used as the per-file subdirectory name under
            the parent output directory. ``enrich_doc_nav_summaries`` looks
            for ``{parent_dir}/{segment}/doc_nav.json``.
        use_llm: If True, use LLM aggregation for multi-child summaries.

    Returns:
        The document top summary string (possibly empty).
    """
    from app.services.connect_builder.summary_builder import (
        enrich_doc_nav_summaries,
        ensure_doc_nav_json,
        load_nav_top_summary,
    )

    add_dir = parse_output.output_dir
    parent_dir = os.path.dirname(add_dir)

    try:
        ensure_doc_nav_json(
            add_dir,
            [],
            source_file_name=source_file_name,
            overwrite=False,
        )
        enrich_doc_nav_summaries(parent_dir, source_file=segment, use_llm=use_llm)
        return load_nav_top_summary(add_dir, source_file_name)
    except Exception as exc:
        logger.warning(
            f"doc_nav enrichment failed (non-fatal) for {source_file_name}: {exc}"
        )
        return ""


def write_zip_package(
    parse_output: Any,
    formatted_chunks: list[dict],
    doc_nav: dict,
    manifest: dict,
    job_id: str,
    temp_dir: str,
) -> str:
    """Write a Knowhere result ZIP package for the parsed document.

    Args:
        parse_output: The ``ParseOutput`` returned by :func:`run_parse`.
        formatted_chunks: Formatted chunks (with resolved ``file_path``).
        doc_nav: Navigation tree (written to ``doc_nav.json`` in the ZIP).
        manifest: Manifest dict (written to ``manifest.json`` in the ZIP).
        job_id: Job identifier used to derive the ZIP filename
            (``result_{job_id}.zip``).
        temp_dir: Directory where the ZIP file is written.

    Returns:
        Absolute path to the written ZIP file.

    Raises:
        OutputError: If writing the ZIP package fails.
    """
    from shared.services.storage.zip_package_writer import (
        ZipPackageWriteRequest,
        ZipPackageWriter,
    )
    from shared.services.storage.zip_result_resources import ZipResourceCollector

    try:
        collector = ZipResourceCollector()
        resources = collector.collect(
            chunks=formatted_chunks,
            add_dir=parse_output.output_dir,
        )
        writer = ZipPackageWriter()
        artifact = writer.write(
            ZipPackageWriteRequest(
                job_id=job_id,
                add_dir=parse_output.output_dir,
                formatted_chunks=formatted_chunks,
                image_files=resources.image_files,
                table_files=resources.table_files,
                doc_nav=doc_nav,
                manifest=manifest,
                temp_dir=temp_dir,
            )
        )
        return artifact.zip_file_path
    except OutputError:
        raise
    except Exception as exc:
        raise OutputError(f"Failed to write ZIP package: {exc}") from exc


def _write_json(path: str, payload: Any) -> None:
    """Write ``payload`` as UTF-8 JSON with indent=2 to ``path``.

    Raises:
        OutputError: If the write fails.
    """
    try:
        with open(path, "w", encoding="utf-8") as file_obj:
            json.dump(payload, file_obj, ensure_ascii=False, indent=2)
    except Exception as exc:
        raise OutputError(f"Failed to write {path}: {exc}") from exc
