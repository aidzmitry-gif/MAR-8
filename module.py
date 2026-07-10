"""Модуль Marketing (Маркетинг) — реализация ModuleContract."""
from __future__ import annotations

from core.runtime.contract import ModuleContract, Widget
from core.runtime.core import Core
from modules.marketing import routes, seo_routes
from modules.marketing.seo_events import on_lead_received


class MarketingModule(ModuleContract):
    name = "marketing"
    version = "0.1.0"
    api_prefix = "/marketing"

    def register(self, core: Core) -> None:
        core.include_router(routes.router, prefix=self.api_prefix)
        core.include_router(seo_routes.router, prefix=self.api_prefix)
        # Разрыв контракта (было "sales.lead.received" — легаси-имя, лиды его больше не
        # эмитят): модуль leads публикует "leads.lead.received" с utm_source/utm_medium/
        # utm_campaign/landing_url (см. modules/leads/events.py, routes.py) — те же ключи,
        # что читает on_lead_received.
        core.subscribe("leads.lead.received", on_lead_received)
        core.register_widget(Widget("marketing", "Маркетинг", source="marketing.campaigns"))


def get_module() -> ModuleContract:
    return MarketingModule()
