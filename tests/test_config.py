"""Tests for ``ParserConfig``, ``ParseOptions``, and ``bootstrap_runtime``."""

from __future__ import annotations

import os

from knowhere_parse import ParseOptions, ParserConfig
from knowhere_parse.runtime import bootstrap_runtime


def test_apply_to_env_sets_expected_keys() -> None:
    """Non-default fields are pushed to ``os.environ`` with the SDK's key names."""
    config = ParserConfig(
        mineru_api_keys="abc",
        llm_api_key="xyz",
        llm_model="my-model",
        image_model="my-vlm",
        tmp_path="/tmp/x",
    )
    config.apply_to_env()
    assert os.environ["MINERU_API_KEYS"] == "abc"
    assert os.environ["DS_KEY"] == "xyz"
    assert os.environ["NORMOL_MODEL"] == "my-model"
    assert os.environ["IMAGE_MODEL"] == "my-vlm"
    assert os.environ["TMP_PATH"] == "/tmp/x"


def test_apply_to_env_defaults_tmp_path() -> None:
    """``TMP_PATH`` is always written, even when ``tmp_path`` is left empty."""
    ParserConfig().apply_to_env()
    assert os.environ.get("TMP_PATH"), (
        "TMP_PATH should always be set after apply_to_env()"
    )


def test_parse_options_to_kwargs() -> None:
    """``to_kwargs`` exposes every option field under the expected key names."""
    options = ParseOptions(summary_image=False, doc_type="docx")
    kwargs = options.to_kwargs()
    expected_keys = {
        "llm_histories",
        "smart_title_parse",
        "summary_image",
        "summary_table",
        "summary_txt",
        "stopwords",
        "doc_type",
        "add_frag_desc",
    }
    assert set(kwargs.keys()) == expected_keys
    assert kwargs["summary_image"] is False
    assert kwargs["doc_type"] == "docx"


def test_bootstrap_runtime_idempotent(monkeypatch) -> None:
    """The first ``bootstrap_runtime`` call applies the config; later calls are
    no-ops for env mutation. Reset ``_BOOTSTRAPPED`` so this test is isolated
    from the conftest's parser fixture bootstrap.
    """
    import knowhere_parse.runtime as rt

    # Reset the module-global flag so the FIRST call within this test really
    # is the first call. monkeypatch restores the original value on teardown.
    monkeypatch.setattr(rt, "_BOOTSTRAPPED", False)

    bootstrap_runtime(ParserConfig(mineru_api_keys="first"))
    bootstrap_runtime(ParserConfig(mineru_api_keys="second"))

    assert os.environ["MINERU_API_KEYS"] == "first", (
        "bootstrap_runtime must be idempotent — second config must be ignored"
    )
