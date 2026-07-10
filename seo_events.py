"""Подписчики marketing на события других модулей (Phase D — атрибуция SEO)."""
from __future__ import annotations

import logging

from sqlalchemy import select

logger = logging.getLogger("aios.marketing.seo")


async def on_lead_received(payload: dict, ctx) -> None:
    """``leads.lead.received`` → атрибуция лида к SEO-кампании по UTM."""
    if ctx is None:
        return

    from modules.marketing.models import Campaign

    utm_campaign = str(payload.get("utm_campaign") or payload.get("utmCampaign") or "").strip()
    utm_source = str(payload.get("utm_source") or payload.get("utmSource") or "").strip()
    landing_url = str(payload.get("landing_url") or payload.get("landingUrl") or "").strip()

    if not utm_campaign and not utm_source and not landing_url:
        return

    campaign = None
    if utm_campaign:
        campaign = (
            await ctx.session.execute(
                select(Campaign).where(Campaign.utm_campaign == utm_campaign)
            )
        ).scalar_one_or_none()
    if campaign is None and utm_source == "seo":
        campaign = (
            await ctx.session.execute(
                select(Campaign).where(Campaign.channel == "seo").order_by(Campaign.id.desc())
            )
        ).scalar_one_or_none()

    if campaign is None:
        logger.debug(
            "Marketing SEO: лид #%s без совпадения кампании (utm=%s, source=%s)",
            payload.get("lead_id"),
            utm_campaign,
            utm_source,
        )
        return

    campaign.leads += 1
    logger.info(
        "Marketing SEO: лид #%s атрибутирован кампании «%s» (#%s)",
        payload.get("lead_id"),
        campaign.name,
        campaign.id,
    )
