"""Search API schemas."""

from typing import Any

from pydantic import BaseModel, ConfigDict


class SearchResponse(BaseModel):
    """Search results response."""

    model_config = ConfigDict(from_attributes=True)

    query: str
    console: str | None
    total: int
    limit: int
    offset: int
    results: list[dict[str, Any]]
