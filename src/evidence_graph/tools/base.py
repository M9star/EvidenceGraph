from datetime import datetime
from typing import Protocol

from pydantic import BaseModel

from evidence_graph.state.models import CountryCode, IncentiveRecord


class ToolError(Exception):
    pass


class ToolPolicyError(ToolError):
    pass


class ToolUnavailableError(ToolError):
    pass


class ToolPermanentError(ToolError):
    """A page or host will not become usable if we retry (403, PDF, 404)."""


class SearchHit(BaseModel):
    url: str
    title: str


class FetchedPage(BaseModel):
    url: str
    title: str
    text: str
    retrieved_at: datetime
    artifact_id: str | None = None


class ResearchToolkit(Protocol):
    def search(self, query: str, country: CountryCode) -> list[SearchHit]: ...

    def fetch(self, url: str, country: CountryCode) -> FetchedPage: ...

    def extract(
        self, page: FetchedPage, country: CountryCode, feedback: str | None = None
    ) -> list[IncentiveRecord]: ...


class SearchProvider(Protocol):
    def search(self, query: str, country: CountryCode) -> list[SearchHit]: ...
