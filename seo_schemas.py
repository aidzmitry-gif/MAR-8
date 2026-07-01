"""Pydantic-схемы SEO-интеграции (MAR-8 Phase A)."""
from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class SeoWebhookEnvelope(BaseModel):
    """Входящее событие от SEO-платформы (контракт webhook v1)."""

    model_config = ConfigDict(populate_by_name=True)

    event_type: str = Field(alias="eventType")
    version: int = 1
    payload: dict


class SeoProjectLinkIn(BaseModel):
    """Ручная привязка SEO-проекта к контрагенту и сайту."""

    external_project_id: str
    name: str
    domain: str
    counterparty_id: int | None = None
    region: str = ""
    status: str = "active"


class SeoProjectOut(BaseModel):
    """Сводка SEO-проекта для виджета MAR-8."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    external_project_id: str
    name: str
    domain: str = ""
    region: str = ""
    status: str
    keyword_count: int = Field(0, serialization_alias="keywordCount")
    visibility: float = 0
    task_count: int = Field(0, serialization_alias="taskCount")
    last_check: datetime | None = Field(None, serialization_alias="lastCheck")


class SeoProjectsSummaryOut(BaseModel):
    total_projects: int = Field(serialization_alias="totalProjects")
    active_projects: int = Field(serialization_alias="activeProjects")
    total_keywords: int = Field(serialization_alias="totalKeywords")
    total_tasks: int = Field(serialization_alias="totalTasks")

    model_config = ConfigDict(populate_by_name=True)


class SeoWebhookResult(BaseModel):
    ok: bool = True
    event_type: str
    handled: bool = True


class SeoTaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: int
    external_task_id: str = Field(serialization_alias="externalTaskId")
    title: str
    type: str = ""
    priority: str = "medium"
    status: str = "new"
    url: str = ""
    cluster_name: str = Field("", serialization_alias="clusterName")
    assigned_to: str = Field("", serialization_alias="assignedTo")


class SeoVisibilityPointOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    date: str
    visibility: float


class SeoDashboardOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    project: SeoProjectOut
    visibility_history: list[SeoVisibilityPointOut] = Field(
        default_factory=list, serialization_alias="visibilityHistory"
    )
    priority_tasks: list[SeoTaskOut] = Field(default_factory=list, serialization_alias="priorityTasks")
    quick_wins: list[dict] = Field(default_factory=list, serialization_alias="quickWins")
    top10_count: int = Field(0, serialization_alias="top10Count")
    critical_tasks: int = Field(0, serialization_alias="criticalTasks")


class SeoAttentionItemOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    kind: str = "task"
    project_id: int = Field(serialization_alias="projectId")
    project_name: str = Field(serialization_alias="projectName")
    title: str
    priority: str
    url: str = ""


class SeoDeepLinkOut(BaseModel):
    url: str
