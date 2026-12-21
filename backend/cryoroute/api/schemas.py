from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class LocksIn(BaseModel):
    force_day: dict[str, int] = Field(default_factory=dict, description="customer id -> day index (0-based)")
    exclude: list[str] = Field(default_factory=list)
    pin: dict[str, tuple[int, str]] = Field(default_factory=dict, description="customer id -> (day, tanker id)")


class PlanRequest(BaseModel):
    policy: Literal["alns", "baseline"] = "alns"
    horizon: int = Field(3, ge=1, le=5)
    locks: LocksIn = Field(default_factory=LocksIn)
    unavailable: list[tuple[int, str]] = Field(default_factory=list, description="(day, tanker id) off the road")
    seed: int = 1
    iterations: int = Field(600, ge=10, le=5000)


class AssistantRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    plan_id: str


class TwinRequest(BaseModel):
    scenario: Literal["base", "surge", "tanker_down", "winter"] = "base"
