"""Schema and parser for idea-catalog entries (contract: ``research/ideas/CONTRACT.md``)."""

from __future__ import annotations

import json
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

Category = Literal[
    "order_flow",
    "microstructure",
    "event_macro",
    "auction_supply",
    "calendar_seasonality",
    "cross_asset",
    "curve_rv",
    "cash_rv",
    "basis_repo",
    "stir_policy",
    "swaps_spreads",
    "vol_options",
    "positioning_flows",
    "technical_indicator",
    "sentiment_text",
    "alternative_data",
    "ml_method",
    "regime_filter",
    "risk_execution",
    "other",
]
TradeType = Literal[
    "duration", "curve", "fly", "basis", "cusip_rv", "spread", "stir", "any", "conditioner"
]
DataAccess = Literal[
    "have_databento", "databento_buy", "free", "paid_other", "bloomberg", "unknown"
]
SourceType = Literal[
    "journal",
    "working_paper",
    "central_bank",
    "preprint",
    "book",
    "blog",
    "forum",
    "social",
    "sell_side_public",
    "podcast_video",
    "repo",
    "skill",
    "vendor_doc",
    "competition",
    "other",
]
ReadLevel = Literal["full", "abstract", "snippet"]
Grade = Literal["A", "B", "C", "D", "E"]
Relevance = Literal["direct", "transfer", "speculative"]
SelfVerdict = Literal["keep", "maybe", "drop", ""]
HorizonClass = Literal["intraday", "daily", "multiday", "weekly_plus", ""]
Attribution = Literal["documented", "reported", "hearsay", "inferred", ""]

AGENT_PREFIX = {"codex": "CX", "grok": "GK", "agy": "GM", "claude": "CL"}
MAX_QUOTE_WORDS = 25  # contract says 20; allow small overrun, flag above this


class Idea(BaseModel):
    """One catalog entry. Field meanings are defined in the contract."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^(CX|GK|GM|CL)-\d{3}$")
    title: str = Field(min_length=3)
    category: Category
    mechanism: str
    signal_definition: str
    horizon_min: str
    instruments: list[str]
    trade_type: TradeType
    data_needed: list[str]
    data_access: DataAccess
    source_type: SourceType
    source_title: str
    authors: str
    year: int | None
    url: str
    doi_or_arxiv: str
    evidence_quote: str
    read_level: ReadLevel
    reported_effect: str
    evidence_grade: Grade
    intraday_relevance: Relevance
    costs_risks: str
    novel: bool
    # Round 3 (multilingual hunt + self-judgment); optional so rounds 1-2 still parse.
    source_language: str = "en"
    quote_en: str = ""
    self_plausibility: int | None = Field(default=None, ge=1, le=5)
    self_novelty: int | None = Field(default=None, ge=1, le=5)
    self_verdict: SelfVerdict = ""
    self_reasoning: str = ""
    testable_now: bool | None = None
    quick_test: str = ""
    # Round 4 (whole UST desk: cash RV, basis, STIR); optional so earlier rounds still parse.
    horizon_class: HorizonClass = ""
    # Round 6 (hedge-fund pod strategies): who the source says runs it, and how firmly.
    pod_firms: list[str] = Field(default_factory=list)
    attribution: Attribution = ""

    @field_validator("year", mode="before")
    @classmethod
    def _year(cls, v: object) -> object:
        return None if v in ("", None) else v

    @field_validator("url")
    @classmethod
    def _url(cls, v: str) -> str:
        if v and not re.match(r"^https?://", v):
            msg = f"url must be http(s): {v!r}"
            raise ValueError(msg)
        return v


_FENCE = re.compile(r"```(?:jsonl|json)?\s*\n(.*?)```", re.DOTALL)


def extract_jsonl(text: str) -> list[str]:
    """Return the JSON-object lines of the first ```jsonl fenced block (falls back to any fence)."""
    tagged = re.search(r"```jsonl\s*\n(.*?)```", text, re.DOTALL)
    m = tagged or _FENCE.search(text)
    if m is None:
        return []
    return [ln.strip() for ln in m.group(1).splitlines() if ln.strip().startswith("{")]


def parse_ideas(text: str) -> tuple[list[Idea], list[tuple[int, str]]]:
    """Parse an agent answer into ideas.

    Returns:
        (valid ideas, [(line number within the block, error message)]). Invalid lines are
        reported, never silently dropped.
    """
    ideas: list[Idea] = []
    errors: list[tuple[int, str]] = []
    for i, line in enumerate(extract_jsonl(text), start=1):
        try:
            ideas.append(Idea.model_validate(json.loads(line)))
        except (json.JSONDecodeError, ValidationError) as e:
            errors.append((i, str(e).splitlines()[0] if str(e) else type(e).__name__))
    return ideas, errors
