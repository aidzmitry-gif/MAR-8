"""Pydantic-схемы модуля Marketing."""
from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class CampaignCreate(BaseModel):
    name: str
    channel: str = ""
    budget: float = 0
    leads: int = 0
    utm_source: str = ""
    utm_medium: str = ""
    utm_campaign: str = ""
    goal: str = ""


class CampaignOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    channel: str
    budget: str  # Decimal → str, BYN-совместимо
    leads: int
    utm_source: str = ""
    utm_medium: str = ""
    utm_campaign: str = ""
    goal: str = ""


class CampaignAttributionOut(BaseModel):
    """UTM-отчёт: кампания с накопленным счётчиком атрибутированных лидов."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    channel: str
    utm_source: str
    utm_medium: str
    utm_campaign: str
    leads: int
    budget: str  # Decimal → str, BYN
    goal: str
