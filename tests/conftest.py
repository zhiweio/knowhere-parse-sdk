"""Pytest configuration for the Knowhere Parse SDK test suite.

Sets required environment variables BEFORE any ``knowhere_parse`` import so
the shared ``settings`` singleton materialises with stub credentials and the
LLM mock enabled. Uses ``os.environ.setdefault`` so individual tests remain
free to override.
"""

from __future__ import annotations

import os
from pathlib import Path

# Env must be in place before importing knowhere_parse (the settings singleton
# is built at import time of shared.core.config).
os.environ.setdefault("TMP_PATH", "/tmp/knowhere_test")
os.environ.setdefault("DS_KEY", "test-key")
os.environ.setdefault("MINERU_API_KEYS", "test-mineru")
os.environ.setdefault("LLM_MOCK_ENABLED", "true")

os.makedirs("/tmp/knowhere_test", exist_ok=True)

import pytest  # noqa: E402

from knowhere_parse import KnowhereParser  # noqa: E402


@pytest.fixture
def tmp_output_dir(tmp_path: Path) -> str:
    """Fresh per-test output directory under pytest's tmp_path."""
    out = tmp_path / "output"
    out.mkdir(parents=True, exist_ok=True)
    return str(out)


@pytest.fixture
def parser() -> KnowhereParser:
    """Construct an env-driven ``KnowhereParser``.

    ``bootstrap_runtime`` is idempotent (module-global ``_BOOTSTRAPPED``), so
    constructing the parser multiple times across tests is safe — the first
    call wins and applies the env-driven config.
    """
    return KnowhereParser()


@pytest.fixture
def sample_md_path() -> str:
    """Absolute path to the worker test fixture ``sample.md``.

    NOTE: this path assumes the SDK repo lives at ``knowhere-parse-sdk-standalone/``
    inside the knowhere monorepo (so ``parents[2]`` resolves to the monorepo root,
    where ``apps/worker/tests/fixtures/sample.md`` lives). This is a TEMPORARY
    workaround for in-monorepo verification. When the standalone repo is moved to
    its own GitHub repo, the fixture strategy must change — either ship fixtures
    with the SDK, download them, or skip the e2e test when the fixture is absent.
    """
    return str(
        Path(__file__).resolve().parents[2]
        / "apps"
        / "worker"
        / "tests"
        / "fixtures"
        / "sample.md"
    )
