import re
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from evidence_graph.llm.base import ModelError, StructuredModel
from evidence_graph.state.models import Citation, CountryCode, IncentiveRecord
from evidence_graph.tools.base import FetchedPage, ToolUnavailableError

SYSTEM_PROMPT = """\
You extract electric-vehicle incentives from ONE official government web page.

Rules:
- Use only the page text you are given. Never use outside knowledge.
- name, benefit, and eligibility MUST be English, even when the page is French,
  German, or another language. Translate those fields. Keep official program
  names in parentheses, for example "Electric passenger-vehicle bonus (coup de pouce)".
- quotes: copy 1 to 3 short passages from the page EXACTLY as written, in the page's own
  language, character for character. Never translate a quote.
- Every number you write (amounts, prices, dates, limits) must appear in the page text.
- If the page describes no incentive, return {"incentives": []}.
"""

ENGLISH_PROMPT = """\
Rewrite name, benefit, and eligibility into clear English.
Keep a proper program name in parentheses if you translate it.
Do not add facts. Do not change the meaning of numbers.
Return the same number of incentives, in the same order.
"""

# Summary fields only. Quotes stay verbatim so the citation checker can find them.
_SOURCE_LANGUAGE = re.compile(
    r"[àâäéèêëïîôùûüçöüß]"
    r"|\b(?:les|des|pour|selon|ménages|véhicules|bonification|résidant|inférieur"
    r"|oder|zwischen|können|förderung|einkommen|privatpersonen|fahrzeuge)\b",
    re.IGNORECASE,
)


class _ExtractedIncentive(BaseModel):
    name: str = Field(min_length=1)
    benefit: str = Field(min_length=1)
    eligibility: list[str]
    quotes: list[str] = Field(min_length=1, max_length=3)


class _Extraction(BaseModel):
    incentives: list[_ExtractedIncentive] = Field(default_factory=list)


class _EnglishFields(BaseModel):
    name: str = Field(min_length=1)
    benefit: str = Field(min_length=1)
    eligibility: list[str]


class _EnglishBatch(BaseModel):
    incentives: list[_EnglishFields]


EXTRACTION_SCHEMA: dict[str, Any] = _Extraction.model_json_schema()
ENGLISH_SCHEMA: dict[str, Any] = _EnglishBatch.model_json_schema()


def summary_needs_english(name: str, benefit: str, eligibility: list[str]) -> bool:
    text = " ".join([name, benefit, *eligibility])
    return _SOURCE_LANGUAGE.search(text) is not None


class LlmExtractor:
    """Turns one fetched page into cited IncentiveRecords using any StructuredModel."""

    def __init__(self, model: StructuredModel, max_chars: int = 12_000) -> None:
        self._model = model
        self._max_chars = max_chars

    def extract(
        self, page: FetchedPage, country: CountryCode, feedback: str | None = None
    ) -> list[IncentiveRecord]:
        prompt = self._prompt(page, country, feedback)
        try:
            raw = self._model.generate_json(SYSTEM_PROMPT, prompt, EXTRACTION_SCHEMA)
        except ModelError as exc:
            raise ToolUnavailableError(f"extract {page.url}: {exc}") from exc

        items = raw.get("incentives")
        records: list[IncentiveRecord] = []
        for item in items if isinstance(items, list) else []:
            try:
                parsed = _ExtractedIncentive.model_validate(item)
            except ValidationError:
                continue
            records.append(self._to_record(parsed, page))
        return self._english_summaries(records)

    def _prompt(self, page: FetchedPage, country: CountryCode, feedback: str | None) -> str:
        parts = [
            f"Country: {country}",
            f"Page URL: {page.url}",
            f"Page title: {page.title}",
            "Page text:",
            "<<<",
            page.text[: self._max_chars],
            ">>>",
        ]
        if feedback:
            parts += [
                "Your previous answer was rejected for these reasons. Fix them, and drop any "
                "incentive you cannot support with an exact quote:",
                feedback,
            ]
        return "\n".join(parts)

    def _english_summaries(self, records: list[IncentiveRecord]) -> list[IncentiveRecord]:
        """Translate summary fields when the model copied the page language. Quotes stay."""
        if not records or not any(
            summary_needs_english(record.name, record.benefit, record.eligibility)
            for record in records
        ):
            return records
        payload = {
            "incentives": [
                {
                    "name": record.name,
                    "benefit": record.benefit,
                    "eligibility": record.eligibility,
                }
                for record in records
            ]
        }
        try:
            raw = self._model.generate_json(ENGLISH_PROMPT, str(payload), ENGLISH_SCHEMA)
        except ModelError:
            return records
        translated = raw.get("incentives") if isinstance(raw, dict) else None
        if not isinstance(translated, list) or len(translated) != len(records):
            return records
        updated: list[IncentiveRecord] = []
        for record, item in zip(records, translated, strict=True):
            try:
                fields = _EnglishFields.model_validate(item)
            except ValidationError:
                return records
            rules = [rule.strip() for rule in fields.eligibility if rule.strip()]
            updated.append(
                record.model_copy(
                    update={
                        "name": fields.name.strip(),
                        "benefit": fields.benefit.strip(),
                        "eligibility": rules,
                    }
                )
            )
        return updated

    @staticmethod
    def _to_record(item: _ExtractedIncentive, page: FetchedPage) -> IncentiveRecord:
        quotes = [q.strip() for q in item.quotes if q.strip()] or [None]
        return IncentiveRecord(
            name=item.name.strip(),
            benefit=item.benefit.strip(),
            eligibility=[rule.strip() for rule in item.eligibility if rule.strip()],
            citations=[
                Citation(url=page.url, title=page.title, retrieved_at=page.retrieved_at, quote=q)
                for q in quotes
            ],
        )
