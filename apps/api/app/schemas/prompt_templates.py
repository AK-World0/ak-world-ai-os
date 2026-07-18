from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

PromptCategory = Literal["Text", "Image", "Video", "Voice"]
PromptIndustry = Literal["Marketing", "Social Media", "Technology", "Service"]
PromptDifficulty = Literal["Beginner", "Intermediate", "Advanced"]
PromptAccessTier = Literal["Plan 1+", "Plan 2+", "Plan 3+", "Plan 4+", "Complete OS"]


class PromptTemplateCreate(BaseModel):
    template_key: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    title: str = Field(min_length=2, max_length=220)
    description: str = Field(min_length=2, max_length=2000)
    category: PromptCategory
    industry: PromptIndustry
    difficulty: PromptDifficulty = "Beginner"
    variables: list[str] = Field(default_factory=list, max_length=40)
    prompt: str = Field(min_length=2, max_length=12000)
    access_tier: PromptAccessTier = "Plan 1+"
    metadata: dict[str, Any] = Field(default_factory=dict)


class PromptTemplateUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=220)
    description: str | None = Field(default=None, min_length=2, max_length=2000)
    category: PromptCategory | None = None
    industry: PromptIndustry | None = None
    difficulty: PromptDifficulty | None = None
    variables: list[str] | None = Field(default=None, max_length=40)
    prompt: str | None = Field(default=None, min_length=2, max_length=12000)
    access_tier: PromptAccessTier | None = None
    metadata: dict[str, Any] | None = None


class PromptTemplateRead(BaseModel):
    id: str
    template_key: str
    title: str
    description: str
    category: str
    industry: str
    difficulty: str
    variables: list[str]
    prompt: str
    access_tier: str
    is_builtin: bool
    is_active: bool
    created_by_user_id: str | None
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime
