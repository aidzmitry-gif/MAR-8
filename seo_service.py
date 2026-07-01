"""Запросы SEO-данных для BFF MAR-8."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from modules.marketing.models import SeoProject, SeoSnapshot, SeoTask, Site
from modules.marketing.seo_schemas import (
    SeoAttentionItemOut,
    SeoDashboardOut,
    SeoDeepLinkOut,
    SeoProjectOut,
    SeoTaskOut,
    SeoVisibilityPointOut,
)


async def projects_with_snapshots(session: AsyncSession) -> list[SeoProjectOut]:
    latest = (
        select(
            SeoSnapshot.seo_project_id,
            func.max(SeoSnapshot.snapshot_date).label("max_date"),
        )
        .group_by(SeoSnapshot.seo_project_id)
        .subquery()
    )
    snap = aliased(SeoSnapshot)
    stmt = (
        select(SeoProject, Site, snap)
        .outerjoin(Site, SeoProject.site_id == Site.id)
        .outerjoin(latest, latest.c.seo_project_id == SeoProject.id)
        .outerjoin(
            snap,
            (snap.seo_project_id == SeoProject.id) & (snap.snapshot_date == latest.c.max_date),
        )
        .order_by(SeoProject.id.desc())
    )
    rows = (await session.execute(stmt)).all()

    task_rows = (
        await session.execute(
            select(SeoTask.seo_project_id, func.count())
            .group_by(SeoTask.seo_project_id)
        )
    ).all()
    task_counts = {pid: cnt for pid, cnt in task_rows}

    result: list[SeoProjectOut] = []
    for project, site, snapshot in rows:
        last_check = project.last_sync_at
        if snapshot and last_check is None:
            last_check = datetime.combine(snapshot.snapshot_date, datetime.min.time(), tzinfo=timezone.utc)
        task_count = task_counts.get(project.id, 0)
        if task_count == 0 and snapshot:
            if isinstance(snapshot.payload, dict) and "task_count" in snapshot.payload:
                task_count = int(snapshot.payload["task_count"])
            elif snapshot.critical_tasks:
                task_count = snapshot.critical_tasks
        result.append(
            SeoProjectOut(
                id=project.id,
                external_project_id=project.external_project_id,
                name=project.name,
                domain=site.domain if site else "",
                region=site.region if site else "",
                status=project.status,
                keyword_count=snapshot.total_keywords if snapshot else 0,
                visibility=float(snapshot.visibility) if snapshot else 0,
                task_count=task_count,
                last_check=last_check,
            )
        )
    return result


async def get_project_or_404(session: AsyncSession, project_id: int) -> SeoProjectOut:
    for row in await projects_with_snapshots(session):
        if row.id == project_id:
            return row
    raise HTTPException(status_code=404, detail="SEO-проект не найден")


async def list_project_tasks(session: AsyncSession, project_id: int) -> list[SeoTaskOut]:
    await get_project_or_404(session, project_id)
    rows = (
        await session.execute(
            select(SeoTask)
            .where(SeoTask.seo_project_id == project_id)
            .order_by(SeoTask.priority, SeoTask.id.desc())
        )
    ).scalars().all()
    return [SeoTaskOut.model_validate(r) for r in rows]


async def list_visibility_history(
    session: AsyncSession, project_id: int, limit: int = 30
) -> list[SeoVisibilityPointOut]:
    await get_project_or_404(session, project_id)
    rows = (
        await session.execute(
            select(SeoSnapshot)
            .where(SeoSnapshot.seo_project_id == project_id)
            .order_by(SeoSnapshot.snapshot_date.desc())
            .limit(limit)
        )
    ).scalars().all()
    points = [
        SeoVisibilityPointOut(date=r.snapshot_date.isoformat(), visibility=float(r.visibility))
        for r in reversed(rows)
    ]
    if points:
        return points
    latest = rows[0] if rows else None
    if latest is None:
        latest = (
            await session.execute(
                select(SeoSnapshot)
                .where(SeoSnapshot.seo_project_id == project_id)
                .order_by(SeoSnapshot.snapshot_date.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
    if latest and isinstance(latest.payload, dict):
        raw = latest.payload.get("visibility_history") or latest.payload.get("visibilityHistory")
        if isinstance(raw, list):
            return [SeoVisibilityPointOut.model_validate(p) for p in raw]
    return []


async def build_dashboard(session: AsyncSession, project_id: int) -> SeoDashboardOut:
    project = await get_project_or_404(session, project_id)
    tasks = await list_project_tasks(session, project_id)
    visibility = await list_visibility_history(session, project_id)
    priority = [t for t in tasks if t.priority in {"critical", "high"}][:8]
    latest = (
        await session.execute(
            select(SeoSnapshot)
            .where(SeoSnapshot.seo_project_id == project_id)
            .order_by(SeoSnapshot.snapshot_date.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    quick_wins: list[dict] = []
    if latest and isinstance(latest.payload, dict):
        raw = latest.payload.get("quick_wins") or latest.payload.get("quickWins")
        if isinstance(raw, list):
            quick_wins = raw
    return SeoDashboardOut(
        project=project,
        visibility_history=visibility,
        priority_tasks=priority,
        quick_wins=quick_wins,
        top10_count=latest.top10_count if latest else 0,
        critical_tasks=latest.critical_tasks if latest else 0,
    )


async def list_attention(session: AsyncSession, limit: int = 20) -> list[SeoAttentionItemOut]:
    rows = (
        await session.execute(
            select(SeoTask, SeoProject)
            .join(SeoProject, SeoTask.seo_project_id == SeoProject.id)
            .where(SeoTask.priority.in_(("critical", "high")))
            .where(SeoTask.status.notin_(("implemented", "growth_confirmed", "deferred")))
            .order_by(SeoTask.priority, SeoTask.synced_at.desc())
            .limit(limit)
        )
    ).all()
    items: list[SeoAttentionItemOut] = []
    for task, project in rows:
        items.append(
            SeoAttentionItemOut(
                kind="task",
                project_id=project.id,
                project_name=project.name,
                title=task.title,
                priority=task.priority,
                url=task.url,
            )
        )
    return items


async def build_deep_link(session: AsyncSession, project_id: int, ui_base_url: str) -> SeoDeepLinkOut:
    project = (
        await session.execute(select(SeoProject).where(SeoProject.id == project_id))
    ).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="SEO-проект не найден")
    base = ui_base_url.rstrip("/")
    return SeoDeepLinkOut(url=f"{base}/projects/{project.external_project_id}")
