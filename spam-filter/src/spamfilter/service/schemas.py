from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Label = Literal["spam", "suspicious", "ham"]


class ClassifyRequest(BaseModel):
    message_id: Optional[str] = Field(None, max_length=256)
    subject: Optional[str] = Field(None, max_length=5_000)
    body: str = Field(..., max_length=1_000_000)
    body_format: Literal["text", "html", "auto"] = "auto"
    sender: Optional[str] = Field(None, max_length=1_000)  # accepted, not used by the model


class Thresholds(BaseModel):
    spam: float
    suspicious: float


class ClassifyResponse(BaseModel):
    message_id: Optional[str] = None
    label: Label
    spam_score: float
    model_version: str
    thresholds: Thresholds
    applied_policy: Literal["default", "short_message"] = "default"


class BatchRequest(BaseModel):
    messages: list[ClassifyRequest] = Field(..., min_length=1)


class BatchResponse(BaseModel):
    results: list[ClassifyResponse]


class FeedbackRequest(BaseModel):
    message_id: str = Field(..., min_length=1, max_length=256)
    user_label: Literal["spam", "ham"]
    predicted_label: Optional[Label] = None
    spam_score: Optional[float] = Field(None, ge=0.0, le=1.0)
    model_version: Optional[str] = Field(None, max_length=128)
    # Content is optional: storing it requires user consent / privacy review.
    subject: Optional[str] = Field(None, max_length=5_000)
    body: Optional[str] = Field(None, max_length=200_000)


class FeedbackResponse(BaseModel):
    status: Literal["accepted"] = "accepted"
