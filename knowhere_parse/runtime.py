"""Runtime bootstrap for the Knowhere Parse SDK.

Wires SDK configuration into the shared settings singleton, installs an
in-process Redis shim (``local_redis``), and makes the worker app importable
without booting a real Redis server, DB, Celery, or S3.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from knowhere_parse.config import ParserConfig
from knowhere_parse.exceptions import ConfigError
from knowhere_parse.local_redis import install_local_redis

_BOOTSTRAPPED: bool = False

# Upstream knowhere repo for runtime worker cloning. When the worker is not
# pip-installed (the upstream worker has ``package = false`` and no
# ``[build-system]``), runtime.py clones the repo and adds ``apps/worker``
# to ``sys.path`` so ``from app.services...`` resolves without modification
# to the upstream repo.
KNOWHERE_GIT_URL = "https://github.com/Ontos-AI/knowhere.git"
KNOWHERE_GIT_REF = "2026.06.18.1"


def bootstrap_runtime(config: ParserConfig | None = None) -> None:
    """Prepare the runtime: env vars, settings singleton, trackers.

    Idempotent: safe to call multiple times. The first call with a non-None
    config applies it; subsequent calls are no-ops for env mutation.

    Because ``_BOOTSTRAPPED`` is a module global, the very first
    ``KnowhereParser(config)`` call applies the supplied config (env vars);
    later ``KnowhereParser()`` calls skip re-applying. This matches
    the shared ``settings`` singleton semantics — once materialised from env,
    it is not rebuilt. Pass a config on the first call if you need custom
    credentials/urls.
    """
    global _BOOTSTRAPPED

    if not _BOOTSTRAPPED:
        if config is not None:
            config.apply_to_env()
        # Upstream worker code uses Redis for MinerU quota and optional task
        # keys. Patch before any shared/worker Redis client is materialised.
        install_local_redis()
        _ensure_worker_importable()
        _materialise_settings()
        _ensure_tmp_path()
        _BOOTSTRAPPED = True

    _init_trackers()


def _ensure_worker_importable() -> None:
    """Make the worker ``app`` module importable.

    Tries multiple strategies in order:
    1. Already importable (e.g. pip-installed or on sys.path) — do nothing.
    2. Local monorepo development — insert apps/worker onto sys.path.
    3. Published SDK — clone the upstream knowhere repo at a pinned ref
       to a cache directory and insert apps/worker onto sys.path.
    """
    # Strategy 1: already importable
    try:
        import app  # noqa: F401

        return
    except ImportError:
        pass

    # Strategy 2: local monorepo dev (SDK lives inside the knowhere monorepo)
    sdk_dir = Path(__file__).resolve().parent  # knowhere_parse/
    for candidate in [
        sdk_dir.parent.parent / "apps" / "worker",
        sdk_dir.parent.parent.parent / "apps" / "worker",
    ]:
        if (candidate / "app" / "__init__.py").exists():
            sys.path.insert(0, str(candidate))
            return

    # Strategy 3: clone upstream to cache
    cache_base = Path.home() / ".cache" / "knowhere-parse-sdk"
    cache_base.mkdir(parents=True, exist_ok=True)
    repo_cache = cache_base / f"knowhere-{KNOWHERE_GIT_REF}"
    if not (repo_cache / "apps" / "worker" / "app" / "__init__.py").exists():
        if repo_cache.exists():
            import shutil

            shutil.rmtree(repo_cache)
        subprocess.run(
            [
                "git",
                "clone",
                "--depth",
                "1",
                "--branch",
                KNOWHERE_GIT_REF,
                KNOWHERE_GIT_URL,
                str(repo_cache),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    worker_dir = repo_cache / "apps" / "worker"
    if not (worker_dir / "app" / "__init__.py").exists():
        raise ConfigError(
            f"Worker app not found in cloned repo at {worker_dir}. "
            f"The knowhere repo at {KNOWHERE_GIT_URL}@{KNOWHERE_GIT_REF} "
            "may not have the expected directory structure."
        )
    sys.path.insert(0, str(worker_dir))


def _materialise_settings() -> None:
    """Import shared.core.config so the settings singleton is built from env."""
    # The shared AppConfig declares S3_BUCKET_NAME, S3_ACCESS_KEY_ID,
    # S3_SECRET_ACCESS_KEY, S3_TEMP_PATH, and DATABASE_URL as required fields,
    # but the SDK parser pipeline never touches S3 or the database. Inject
    # placeholder env vars (only when the caller has not supplied real ones)
    # so the settings singleton can materialise without forcing the user to
    # configure services they will not use.
    #
    # DATABASE_URL must be a SQLAlchemy-parseable URL because
    # shared.core.database calls create_async_engine() at import time (URL
    # parsing happens then; no connection is opened until a session is used).
    # Use a postgres+asyncpg URL so the asyncpg-specific connect_args emitted
    # by shared.core.database are accepted by the dialect.
    _ensure_stub_env(
        [
            "S3_BUCKET_NAME",
            "S3_ACCESS_KEY_ID",
            "S3_SECRET_ACCESS_KEY",
        ],
        stub_value="sdk-not-configured",
    )
    _ensure_stub_env(
        ["S3_TEMP_PATH"],
        stub_value=os.path.join(tempfile.gettempdir(), "knowhere"),
    )
    _ensure_stub_env(
        ["DATABASE_URL"],
        stub_value="postgresql+asyncpg://sdk:sdk@localhost:5432/sdk",
    )

    # Importing the module triggers AppConfig() construction reading os.environ.
    from shared.core.config import settings  # noqa: F401

    # Ensure required TMP_PATH is set even if caller forgot.
    if not getattr(settings, "TMP_PATH", ""):
        settings.TMP_PATH = os.path.join(tempfile.gettempdir(), "knowhere")


def _ensure_stub_env(names: list[str], stub_value: str) -> None:
    """Set ``names`` to ``stub_value`` in os.environ when not already set."""
    for name in names:
        if not os.environ.get(name):
            os.environ[name] = stub_value


def _ensure_tmp_path() -> None:
    from shared.core.config import settings

    tmp_path = getattr(settings, "TMP_PATH", "")
    if tmp_path:
        os.makedirs(tmp_path, exist_ok=True)


def _init_trackers() -> None:
    """Initialise per-call token and stage trackers (no-op if already active)."""
    # Lazy import — stage_profiler lives in the worker app.
    from app.services.document_parser.support.stage_profiler import (
        get_current_stage_tracker,
        init_stage_tracker,
    )
    from shared.services.ai.token_tracking import (
        get_current_token_tracker,
        init_token_tracker,
    )

    if get_current_token_tracker() is None:
        init_token_tracker()
    if get_current_stage_tracker() is None:
        init_stage_tracker()


def cleanup_trackers() -> None:
    """Tear down per-call trackers. Call after parsing if you own the runtime."""
    from app.services.document_parser.support.stage_profiler import (
        cleanup_stage_tracker,
        get_current_stage_tracker,
    )
    from shared.services.ai.token_tracking import (
        cleanup_token_tracker,
        get_current_token_tracker,
    )

    if get_current_token_tracker() is not None:
        cleanup_token_tracker()
    if get_current_stage_tracker() is not None:
        cleanup_stage_tracker()


def validate_runtime() -> None:
    """Raise ConfigError if required credentials are missing for PDF/LLM work."""
    from shared.core.config import settings

    mineru_keys = getattr(settings, "MINERU_API_KEYS", "") or ""
    ds_key = getattr(settings, "DS_KEY", "") or ""
    gpt_key = getattr(settings, "GPT_API_KEY", "") or ""
    glm_key = getattr(settings, "GLM_API_KEY", "") or ""
    ali_keys = getattr(settings, "ALI_API_KEYS", "") or ""

    has_llm = bool(ds_key or gpt_key or glm_key or ali_keys)
    if not has_llm:
        raise ConfigError(
            "No LLM provider key configured. Set DS_KEY, GPT_API_KEY, GLM_API_KEY, "
            "or ALI_API_KEYS (via env or ParserConfig.llm_api_key)."
        )
    if not mineru_keys:
        raise ConfigError(
            "MINERU_API_KEYS is not set. PDF parsing requires a MinerU API key "
            "(set via env or ParserConfig.mineru_api_keys)."
        )
