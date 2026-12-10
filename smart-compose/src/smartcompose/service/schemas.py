from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, StrictInt, StrictStr


class SuggestRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    # The client sends at most the last 1000 characters; a longer prefix is accepted and its tail used.
    prefix: StrictStr = Field(..., max_length=8000)
    subject: Optional[StrictStr] = Field(None, max_length=200)  # accepted, not used by the model
    max_words: StrictInt = Field(6, ge=1, le=10)


class SuggestResponse(BaseModel):
    suggestion: Optional[str] = None
    score: Optional[float] = None
    model_version: str
