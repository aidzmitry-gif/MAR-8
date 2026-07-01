"""ORM-модели модуля Marketing (схема ``marketing.*``)."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, JSON, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column

from core.db.base import Base


class Site(Base):
    """Сайт клиента — может существовать без привязанного SEO-проекта."""

    __tablename__ = "site"
    __table_args__ = {"schema": "marketing"}

    id: Mapped[int] = mapped_column(primary_key=True)
    counterparty_id: Mapped[int | None] = mapped_column(ForeignKey("counterparty.id"))
    domain: Mapped[str] = mapped_column(String(255), unique=True)
    region: Mapped[str] = mapped_column(String(64), default="", server_default="")
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SeoProject(Base):
    """Привязка SEO-проекта из внешней платформы к CRM."""

    __tablename__ = "seo_project"
    __table_args__ = {"schema": "marketing"}

    id: Mapped[int] = mapped_column(primary_key=True)
    site_id: Mapped[int | None] = mapped_column(ForeignKey("marketing.site.id"))
    campaign_id: Mapped[int | None] = mapped_column(ForeignKey("marketing.campaign.id"))
    external_project_id: Mapped[str] = mapped_column(String(36), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(16), default="active", server_default="active")
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class SeoSnapshot(Base):
    """Периодический снимок метрик SEO-проекта для кокпита MAR-8."""

    __tablename__ = "seo_snapshot"
    __table_args__ = {"schema": "marketing"}

    id: Mapped[int] = mapped_column(primary_key=True)
    seo_project_id: Mapped[int] = mapped_column(ForeignKey("marketing.seo_project.id"))
    snapshot_date: Mapped[date] = mapped_column(Date)
    visibility: Mapped[Decimal] = mapped_column(Numeric(8, 2), default=Decimal("0"), server_default="0")
    total_keywords: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    top10_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    critical_tasks: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    quick_wins: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    payload: Mapped[dict | None] = mapped_column(JSON)


class SeoTask(Base):
    """Зеркало приоритетных SEO-задач из внешней платформы."""

    __tablename__ = "seo_task"
    __table_args__ = {"schema": "marketing"}

    id: Mapped[int] = mapped_column(primary_key=True)
    seo_project_id: Mapped[int] = mapped_column(ForeignKey("marketing.seo_project.id"))
    external_task_id: Mapped[str] = mapped_column(String(36), unique=True)
    title: Mapped[str] = mapped_column(String(255))
    type: Mapped[str] = mapped_column(String(32), default="", server_default="")
    priority: Mapped[str] = mapped_column(String(16), default="medium", server_default="medium")
    status: Mapped[str] = mapped_column(String(32), default="new", server_default="new")
    url: Mapped[str] = mapped_column(String(512), default="", server_default="")
    cluster_name: Mapped[str] = mapped_column(String(255), default="", server_default="")
    assigned_to: Mapped[str] = mapped_column(String(128), default="", server_default="")
    synced_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Campaign(Base):
    """Маркетинговая кампания: название, канал, бюджет, лиды."""

    __tablename__ = "campaign"
    __table_args__ = {"schema": "marketing"}

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    channel: Mapped[str] = mapped_column(String(64), default="", server_default="")
    budget: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"), server_default="0")
    leads: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    utm_source: Mapped[str] = mapped_column(String(128), default="", server_default="")
    utm_medium: Mapped[str] = mapped_column(String(128), default="", server_default="")
    utm_campaign: Mapped[str] = mapped_column(String(255), default="", server_default="")
    goal: Mapped[str] = mapped_column(String(255), default="", server_default="")
    kpi_json: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
