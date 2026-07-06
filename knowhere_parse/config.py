"""SDK configuration — bridges user-supplied config to shared env-driven settings."""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass


@dataclass(frozen=True)
class ParserConfig:
    """User-facing configuration for the Knowhere Parse SDK.

    All fields default so the class can be constructed empty and read from env.
    Call ``apply_to_env()`` to push non-default values into ``os.environ``
    before the shared ``settings`` singleton is materialised.

    Field groups:
      - MinerU (PDF): ``mineru_api_keys``, ``mineru_url``
      - LLM (DeepSeek by default): ``llm_api_key``, ``llm_url``, ``llm_model``,
        ``hierarchy_llm_model`` (empty falls back to ``llm_model``)
      - Vision/image model: ``image_model``, ``image_model_max``
      - Filesystem: ``tmp_path`` (defaults to ``tempfile.gettempdir()/knowhere``)
      - Concurrency: ``summary_max_concurrent``, ``docx_image_summary_max_concurrent``
      - Mocking: ``llm_mock_enabled``
    """

    mineru_api_keys: str = ""
    mineru_url: str = "https://mineru.net/api/v4"
    llm_api_key: str = ""
    llm_url: str = "https://api.deepseek.com/v1"
    llm_model: str = "deepseek-v4-flash"
    hierarchy_llm_model: str = ""
    image_model: str = "qwen3.6-flash"
    image_model_max: str = "qwen3.6-flash"
    tmp_path: str = ""
    summary_max_concurrent: int = 8
    docx_image_summary_max_concurrent: int = 4
    llm_mock_enabled: bool = False

    def apply_to_env(self) -> None:
        """Push non-default fields into ``os.environ``.

        Only fields whose value differs from the empty/default are written,
        so environment-driven configuration still works when a field is left
        at its default. ``tmp_path`` is always written (computed from
        ``tempfile.gettempdir()`` when empty) because ``TMP_PATH`` is required
        by the shared settings singleton.
        """
        defaults = ParserConfig()

        if self.mineru_api_keys:
            os.environ["MINERU_API_KEYS"] = self.mineru_api_keys
        if self.mineru_url != defaults.mineru_url:
            os.environ["MINERU_URL"] = self.mineru_url
        if self.llm_api_key:
            os.environ["DS_KEY"] = self.llm_api_key
        if self.llm_url != defaults.llm_url:
            os.environ["DS_URL"] = self.llm_url
        if self.llm_model != defaults.llm_model:
            os.environ["NORMOL_MODEL"] = self.llm_model
        if self.hierarchy_llm_model:
            os.environ["HIERARCHY_LLM_MODEL"] = self.hierarchy_llm_model
        if self.image_model != defaults.image_model:
            os.environ["IMAGE_MODEL"] = self.image_model
        if self.image_model_max != defaults.image_model_max:
            os.environ["IMAGE_MODEL_MAX"] = self.image_model_max

        tmp_path = self.tmp_path or os.path.join(tempfile.gettempdir(), "knowhere")
        os.environ["TMP_PATH"] = tmp_path

        if self.summary_max_concurrent != defaults.summary_max_concurrent:
            os.environ["SUMMARY_LLM_MAX_CONCURRENT"] = str(self.summary_max_concurrent)
        if (
            self.docx_image_summary_max_concurrent
            != defaults.docx_image_summary_max_concurrent
        ):
            os.environ["DOCX_IMAGE_SUMMARY_MAX_CONCURRENT"] = str(
                self.docx_image_summary_max_concurrent
            )
        if self.llm_mock_enabled != defaults.llm_mock_enabled:
            os.environ["LLM_MOCK_ENABLED"] = str(self.llm_mock_enabled)
