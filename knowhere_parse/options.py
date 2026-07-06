"""Parse options forwarded to the worker parser pipeline."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ParseOptions:
    """Options controlling parser behavior. Mirrors orchestration.parse_input.ParseOptions."""

    llm_histories: int = 5
    smart_title_parse: bool = True
    summary_image: bool = True
    summary_table: bool = True
    summary_txt: bool = True
    stopwords: list[str] | None = None
    doc_type: str = "auto"
    add_frag_desc: str = ""

    def to_kwargs(self) -> dict:
        """Return the dict of kwargs to pass to checkerboard_parse_output."""
        return {
            "llm_histories": self.llm_histories,
            "smart_title_parse": self.smart_title_parse,
            "summary_image": self.summary_image,
            "summary_table": self.summary_table,
            "summary_txt": self.summary_txt,
            "stopwords": self.stopwords,
            "doc_type": self.doc_type,
            "add_frag_desc": self.add_frag_desc,
        }
