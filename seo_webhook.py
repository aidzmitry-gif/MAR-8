"""Обработка входящих SEO-событий и upsert зеркальных таблиц."""
from __future__ import annotations

import hashlib
import hmac
import logging
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.domain.models import SyncLink
from modules.marketing.models import SeoProject, SeoSnapshot, SeoTask, Site

logger = logging.getLogger("aios.marketing.seo")

SUPPORTED_EVENTS = frozenset(
    {
        "marketing.seo.project.linked",
        "marketing.seo.snapshot.updated",
        "marketing.seo.task.created",
        "marketing.seo.task.status_changed",
        "marketing.seo.quick_win.detected",
    }
)


def verify_hmac_signature(body: bytes, secret: str, signature: str) -> bool:
    """Проверить HMAC-SHA256 подпись тела запроса (заголовок X-SEO-Signature)."""
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


async def handle_seo_event(session: AsyncSession, event_type: str, payload: dict) -> bool:
    """Применить SEO-событие к зеркальным таблицам marketing.*."""
    if event_type == "marketing.seo.project.linked":
        await _on_project_linked(session, payload)
        return True
    if event_type == "marketing.seo.snapshot.updated":
        await _on_snapshot_updated(session, payload)
        return True
    if event_type == "marketing.seo.task.created":
        await _on_task_upsert(session, payload)
        return True
    if event_type == "marketing.seo.task.status_changed":
        await _on_task_status_changed(session, payload)
        return True
    if event_type == "marketing.seo.quick_win.detected":
        await _on_quick_win(session, payload)
        return True
    logger.warning("marketing.seo: неизвестный event_type %s", event_type)
    return False


async def _resolve_project(session: AsyncSession, payload: dict) -> SeoProject:
    external_id = str(
        payload.get("external_project_id")
        or payload.get("project_id")
        or payload.get("externalProjectId")
        or ""
    )
    if not external_id:
        raise ValueError("external_project_id обязателен")

    project = (
        await session.execute(
            select(SeoProject).where(SeoProject.external_project_id == external_id)
        )
    ).scalar_one_or_none()
    if project is None:
        await _on_project_linked(
            session,
            {
                "external_project_id": external_id,
                "name": payload.get("name", external_id),
                "domain": payload.get("domain", ""),
            },
        )
        project = (
            await session.execute(
                select(SeoProject).where(SeoProject.external_project_id == external_id)
            )
        ).scalar_one()
    return project


async def _on_project_linked(session: AsyncSession, payload: dict) -> None:
    external_id = str(payload.get("external_project_id") or payload.get("project_id") or "")
    if not external_id:
        raise ValueError("external_project_id обязателен")

    domain = str(payload.get("domain") or "")
    name = str(payload.get("name") or domain or external_id)
    region = str(payload.get("region") or "")
    counterparty_id = payload.get("counterparty_id")
    status = str(payload.get("status") or "active")

    site: Site | None = None
    if domain:
        site = (
            await session.execute(select(Site).where(Site.domain == domain))
        ).scalar_one_or_none()
        if site is None:
            site = Site(
                domain=domain,
                region=region,
                counterparty_id=int(counterparty_id) if counterparty_id is not None else None,
                is_primary=True,
            )
            session.add(site)
            await session.flush()

    project = (
        await session.execute(
            select(SeoProject).where(SeoProject.external_project_id == external_id)
        )
    ).scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if project is None:
        project = SeoProject(
            site_id=site.id if site else None,
            external_project_id=external_id,
            name=name,
            status=status,
            last_sync_at=now,
        )
        session.add(project)
        await session.flush()
    else:
        project.name = name
        project.status = status
        project.last_sync_at = now
        if site and project.site_id is None:
            project.site_id = site.id

    link = (
        await session.execute(
            select(SyncLink).where(
                SyncLink.entity_type == "seo_project",
                SyncLink.system == "seo_platform",
                SyncLink.entity_id == project.id,
            )
        )
    ).scalar_one_or_none()
    if link is None:
        session.add(
            SyncLink(
                entity_type="seo_project",
                entity_id=project.id,
                system="seo_platform",
                external_ref=external_id,
                origin="seo",
                direction="in",
                state="synced",
                last_synced_at=now.replace(tzinfo=None),
            )
        )
    else:
        link.external_ref = external_id
        link.state = "synced"
        link.last_synced_at = now.replace(tzinfo=None)


def _snapshot_extra(payload: dict) -> dict | None:
    extra = dict(payload.get("payload") or {})
    for key in ("visibility_history", "visibilityHistory", "quick_wins", "quickWins", "task_count", "taskCount"):
        if key in payload and key not in extra:
            extra[key] = payload[key]
    return extra or None


async def _on_snapshot_updated(session: AsyncSession, payload: dict) -> None:
    project = await _resolve_project(session, payload)

    raw_date = payload.get("date") or payload.get("snapshot_date")
    snapshot_date = date.fromisoformat(str(raw_date)) if raw_date else date.today()

    visibility = Decimal(str(payload.get("visibility", 0)))
    total_keywords = int(payload.get("total_keywords") or payload.get("keyword_count") or 0)
    top10_count = int(payload.get("top10_count") or 0)
    critical_tasks = int(payload.get("critical_tasks") or 0)
    qw_raw = payload.get("quick_wins")
    quick_wins = len(qw_raw) if isinstance(qw_raw, list) else int(qw_raw or 0)

    session.add(
        SeoSnapshot(
            seo_project_id=project.id,
            snapshot_date=snapshot_date,
            visibility=visibility,
            total_keywords=total_keywords,
            top10_count=top10_count,
            critical_tasks=critical_tasks,
            quick_wins=quick_wins,
            payload=_snapshot_extra(payload),
        )
    )
    project.last_sync_at = datetime.now(timezone.utc)


async def _on_task_upsert(session: AsyncSession, payload: dict) -> None:
    project = await _resolve_project(session, payload)
    external_task_id = str(
        payload.get("external_task_id") or payload.get("task_id") or payload.get("id") or ""
    )
    if not external_task_id:
        raise ValueError("external_task_id обязателен")

    now = datetime.now(timezone.utc)
    task = (
        await session.execute(
            select(SeoTask).where(SeoTask.external_task_id == external_task_id)
        )
    ).scalar_one_or_none()

    fields = {
        "title": str(payload.get("title") or "SEO-задача"),
        "type": str(payload.get("type") or ""),
        "priority": str(payload.get("priority") or "medium"),
        "status": str(payload.get("status") or "new"),
        "url": str(payload.get("url") or ""),
        "cluster_name": str(payload.get("cluster") or payload.get("cluster_name") or ""),
        "assigned_to": str(payload.get("assigned_to") or payload.get("assignedTo") or ""),
    }

    if task is None:
        session.add(
            SeoTask(
                seo_project_id=project.id,
                external_task_id=external_task_id,
                synced_at=now,
                **fields,
            )
        )
    else:
        for key, value in fields.items():
            setattr(task, key, value)
        task.synced_at = now


async def _on_task_status_changed(session: AsyncSession, payload: dict) -> None:
    external_task_id = str(
        payload.get("external_task_id") or payload.get("task_id") or payload.get("id") or ""
    )
    if not external_task_id:
        raise ValueError("external_task_id обязателен")

    task = (
        await session.execute(
            select(SeoTask).where(SeoTask.external_task_id == external_task_id)
        )
    ).scalar_one_or_none()

    if task is None:
        await _on_task_upsert(session, payload)
        return

    status = payload.get("status")
    if status:
        task.status = str(status)
    task.synced_at = datetime.now(timezone.utc)


async def _on_quick_win(session: AsyncSession, payload: dict) -> None:
    """Quick win — дополняем payload последнего снимка (виджет «требует внимания»)."""
    project = await _resolve_project(session, payload)
    latest = (
        await session.execute(
            select(SeoSnapshot)
            .where(SeoSnapshot.seo_project_id == project.id)
            .order_by(SeoSnapshot.snapshot_date.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if latest is None:
        return
    extra = dict(latest.payload or {})
    wins = list(extra.get("quick_wins") or extra.get("quickWins") or [])
    wins.append(
        {
            "keyword": payload.get("keyword"),
            "position": payload.get("position"),
            "frequency": payload.get("frequency"),
            "url": payload.get("url"),
        }
    )
    extra["quick_wins"] = wins[:20]
    latest.payload = extra
