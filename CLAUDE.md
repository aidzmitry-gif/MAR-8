# Модуль marketing — контекст для Claude

**Тип:** git submodule → MAR-8 (правка = коммит в этот репозиторий)
**API-префикс:** `/marketing`
**Схема БД:** `marketing`
**Статус:** заглушка-каркас (одна таблица, минимальный CRUD + запуск кампании)

## Назначение
Учёт маркетинговых кампаний (название, канал, бюджет, лиды). При запуске кампании
публикует событие, по которому sales создаёт лиды в воронке CRM. Точка входа маркетинг→продажи.

## Файлы
- `module.py` — `MarketingModule(ModuleContract)`, фабрика `get_module()`; `name="marketing"`, `version="0.1.0"`, `api_prefix="/marketing"`
- `routes.py` — HTTP-API (`router`, tags=["marketing"])
- `models.py` — ORM-модель `Campaign` (схема `marketing`)
- `schemas.py` — Pydantic `CampaignCreate`, `CampaignOut`
- `__init__.py` — docstring-пакет

## Что регистрирует в ядре (register())
- **Роуты:** `core.include_router(routes.router, prefix="/marketing")`
- **Виджеты:** `core.register_widget(Widget("marketing", "Маркетинг", source="marketing.campaigns"))`
- Подписки / workflow / permissions / roles / telegram — не регистрирует.

## События
- **Публикует:** `marketing.campaign.launched` — payload `{name, leads, channel}`
  (через `core.event_bus.emit(session, ...)` в `launch_campaign`, до `session.commit()`).
- **Подписан на:** ничего.

## Модель данных (таблицы схемы)
- `campaign` (`Campaign`): `id` PK, `name` String(255), `channel` String(64, default ""),
  `budget` Numeric(14,2, default 0), `leads` Integer (default 0), `created_at` DateTime (server_default now()).

## API-эндпоинты (ключевые)
- `GET /marketing/campaigns` — список кампаний (сорт. по `id` desc) → `list[CampaignOut]`
- `POST /marketing/campaigns` — создать кампанию (201) → `CampaignOut`
- `POST /marketing/campaigns/{campaign_id}/launch` — запустить кампанию: эмитит
  `marketing.campaign.launched`; 404 если не найдена → `CampaignOut`

## Межмодульные связи и зависимости
- **marketing → sales:** sales подписан на `marketing.campaign.launched` и создаёт лиды.
  Связь только через событие (outbox), к внутренностям sales модуль не обращается.
- Зависит от ядра: `core.runtime.contract` (ModuleContract, Widget), `core.runtime.core` (Core),
  `core.runtime.deps` (get_core, get_session), `core.db.base` (Base).

## Подводные камни / детали
- Роуты сами вызывают `session.commit()` — отступление от паттерна «репозитории не коммитят»;
  CRUD выполнен прямыми запросами SQLAlchemy, без `core/db/repository.py`.
- `emit` пишет событие в outbox в той же транзакции; `commit()` после `emit` фиксирует и кампанию (без изменений), и событие.
- `CampaignOut` не содержит `created_at` (поле не отдаётся в API).
- `budget` хранится как `Decimal`, но в схемах ходит как `float` — на входе оборачивается `Decimal(str(...))`.