"""SEO-маршруты MAR-8: webhook, registry, список проектов."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.runtime.core import Core
from core.runtime.deps import get_core, get_session
from modules.marketing.models import SeoTask
from modules.marketing.seo_schemas import (
    SeoAttentionItemOut,
    SeoDashboardOut,
    SeoDeepLinkOut,
    SeoProjectLinkIn,
    SeoProjectOut,
    SeoProjectsSummaryOut,
    SeoTaskOut,
    SeoVisibilityPointOut,
    SeoWebhookEnvelope,
    SeoWebhookResult,
)
from modules.marketing.seo_service import (
    build_dashboard,
    build_deep_link,
    list_attention,
    list_project_tasks,
    list_visibility_history,
    projects_with_snapshots,
)
from modules.marketing.seo_webhook import SUPPORTED_EVENTS, handle_seo_event, verify_hmac_signature

logger = logging.getLogger("aios.marketing.seo")

router = APIRouter(prefix="/seo", tags=["marketing-seo"])


@router.post("/webhook", response_model=SeoWebhookResult)
async def seo_webhook(
    request: Request,
    core: Core = Depends(get_core),
    session: AsyncSession = Depends(get_session),
) -> SeoWebhookResult:
    """Приём событий от SEO-платформы (HMAC-SHA256 в ``X-SEO-Signature``)."""
    body = await request.body()
    secret = core.config.seo_webhook_secret
    signature = request.headers.get("X-SEO-Signature", "")

    if secret:
        if not verify_hmac_signature(body, secret, signature):
            raise HTTPException(status_code=403, detail="Неверная подпись SEO webhook")
    else:
        # Пустой секрет: в проде — fail-closed (иначе аноним пишет в marketing-таблицы),
        # в dev — приём открыт для локали (как telegram-webhook). PLATFORM #2.
        if not core.config.environment.lower().startswith("dev"):
            raise HTTPException(status_code=403, detail="SEO webhook secret не настроен")
        logger.warning("marketing.seo: webhook без AIOS_SEO_WEBHOOK_SECRET — приём открыт (dev)")

    try:
        envelope = SeoWebhookEnvelope.model_validate_json(body)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Некорректное тело webhook") from exc

    if envelope.event_type not in SUPPORTED_EVENTS:
        return SeoWebhookResult(event_type=envelope.event_type, handled=False)

    try:
        await handle_seo_event(session, envelope.event_type, envelope.payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    core.event_bus.emit(session, envelope.event_type, envelope.payload)
    await session.commit()
    return SeoWebhookResult(event_type=envelope.event_type)


@router.post("/projects/link", response_model=SeoProjectOut, status_code=201, response_model_by_alias=True)
async def link_seo_project(
    payload: SeoProjectLinkIn,
    core: Core = Depends(get_core),
    session: AsyncSession = Depends(get_session),
) -> SeoProjectOut:
    """Привязать внешний SEO-проект к контрагенту и сайту в CRM."""
    await handle_seo_event(
        session,
        "marketing.seo.project.linked",
        {
            "external_project_id": payload.external_project_id,
            "name": payload.name,
            "domain": payload.domain,
            "region": payload.region,
            "counterparty_id": payload.counterparty_id,
            "status": payload.status,
        },
    )
    core.event_bus.emit(
        session,
        "marketing.seo.project.linked",
        payload.model_dump(),
    )
    await session.commit()
    rows = await projects_with_snapshots(session)
    for row in rows:
        if row.external_project_id == payload.external_project_id:
            return row
    raise HTTPException(status_code=500, detail="Не удалось создать SEO-проект")


@router.get("/projects", response_model=list[SeoProjectOut], response_model_by_alias=True)
async def list_seo_projects(session: AsyncSession = Depends(get_session)) -> list[SeoProjectOut]:
    """Список привязанных SEO-проектов со сводкой из последнего снимка."""
    return await projects_with_snapshots(session)


@router.get("/projects/summary", response_model=SeoProjectsSummaryOut, response_model_by_alias=True)
async def seo_projects_summary(session: AsyncSession = Depends(get_session)) -> SeoProjectsSummaryOut:
    """Агрегированная сводка по SEO-проектам для кокпита."""
    projects = await projects_with_snapshots(session)
    task_total = (
        await session.execute(select(func.count()).select_from(SeoTask))
    ).scalar_one()
    return SeoProjectsSummaryOut(
        total_projects=len(projects),
        active_projects=sum(1 for p in projects if p.status == "active"),
        total_keywords=sum(p.keyword_count for p in projects),
        total_tasks=int(task_total) if task_total else sum(p.task_count for p in projects),
    )


@router.get("/attention", response_model=list[SeoAttentionItemOut], response_model_by_alias=True)
async def seo_attention(
    limit: int = 20,
    session: AsyncSession = Depends(get_session),
) -> list[SeoAttentionItemOut]:
    """Приоритетные SEO-задачи, требующие внимания."""
    return await list_attention(session, limit=limit)


@router.get("/projects/{project_id}", response_model=SeoProjectOut, response_model_by_alias=True)
async def get_seo_project(
    project_id: int,
    session: AsyncSession = Depends(get_session),
) -> SeoProjectOut:
    """Один SEO-проект по CRM id."""
    for project in await projects_with_snapshots(session):
        if project.id == project_id:
            return project
    raise HTTPException(status_code=404, detail="SEO-проект не найден")


@router.get(
    "/projects/{project_id}/dashboard",
    response_model=SeoDashboardOut,
    response_model_by_alias=True,
)
async def get_seo_project_dashboard(
    project_id: int,
    session: AsyncSession = Depends(get_session),
) -> SeoDashboardOut:
    """Дашборд SEO-проекта (видимость, quick wins, приоритетные задачи)."""
    return await build_dashboard(session, project_id)


@router.get(
    "/projects/{project_id}/tasks",
    response_model=list[SeoTaskOut],
    response_model_by_alias=True,
)
async def get_seo_project_tasks(
    project_id: int,
    session: AsyncSession = Depends(get_session),
) -> list[SeoTaskOut]:
    """Зеркало SEO-задач проекта."""
    return await list_project_tasks(session, project_id)


@router.get(
    "/projects/{project_id}/visibility",
    response_model=list[SeoVisibilityPointOut],
    response_model_by_alias=True,
)
async def get_seo_project_visibility(
    project_id: int,
    session: AsyncSession = Depends(get_session),
) -> list[SeoVisibilityPointOut]:
    """История видимости проекта."""
    return await list_visibility_history(session, project_id)


@router.get(
    "/projects/{project_id}/deep-link",
    response_model=SeoDeepLinkOut,
    response_model_by_alias=True,
)
async def get_seo_deep_link(
    project_id: int,
    core: Core = Depends(get_core),
    session: AsyncSession = Depends(get_session),
) -> SeoDeepLinkOut:
    """URL для открытия проекта в SEO UI."""
    return await build_deep_link(session, project_id, core.config.seo_ui_base_url)
