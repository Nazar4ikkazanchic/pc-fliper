"""Асинхронна БД SQLite (flipper.db) + сховище налаштувань key->JSON."""
import json
import os
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy import select, event

DB_PATH = Path(os.environ.get("FLIPPER_DB", Path(__file__).resolve().parents[2] / "flipper.db"))
engine = create_async_engine(f"sqlite+aiosqlite:///{DB_PATH}", echo=False)
SessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@event.listens_for(engine.sync_engine, "connect")
def _sqlite_pragmas(dbapi_connection, _):
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


class Base(DeclarativeBase):
    pass


async def init_db():
    from . import models  # noqa: F401
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await ensure_defaults()
    # Additive migration for databases created by the original prototype.
    async with engine.begin() as conn:
        def migrate(sync_conn):
            from sqlalchemy import inspect, text
            cols = {c['name'] for c in inspect(sync_conn).get_columns('pc_listings')}
            for name, sql_type, default in [('missed_count','INTEGER','0'),('last_snapshot','DATETIME',None),('relisted','BOOLEAN','0')]:
                if name not in cols:
                    sync_conn.execute(text(f'ALTER TABLE pc_listings ADD COLUMN {name} {sql_type} DEFAULT {default or "NULL"}'))
            cols = {c['name'] for c in inspect(sync_conn).get_columns('builds')}
            if 'source' not in cols:
                sync_conn.execute(text("ALTER TABLE builds ADD COLUMN source VARCHAR(20) DEFAULT 'manual'"))
        await conn.run_sync(migrate)
        def add_mode(sync_conn):
            from sqlalchemy import inspect,text
            if 'analysis_mode' not in {c['name'] for c in inspect(sync_conn).get_columns('listings')}:
                sync_conn.execute(text("ALTER TABLE listings ADD COLUMN analysis_mode VARCHAR(20) DEFAULT 'heuristic'"))
        await conn.run_sync(add_mode)


DEFAULT_SETTINGS = {
    "capital_start": 10000,
    "capital_goal": 30000,
    "gold_threshold": 9.0,
    "sound_enabled": True,
    "telegram_token": "",
    "telegram_chat_id": "",
    "ai_provider": "groq",            # groq | gemini | openrouter | custom
    "ai_api_key": "",
    "ai_model": "llama-3.3-70b-versatile",
    "ai_base_url": "",                # для custom OpenAI-compatible
    "ai_rpm": 20,
    "ai_batch_size": 5,
    "scan_min_listings": 120,
    "scan_profile": "balanced",       # careful | balanced | fast
    "scan_price_min": 300,
    "scan_price_max": 6000,
    "scan_delivery_only": False,
    "scan_region": "",
    "market_price_min": 7000,
    "market_price_max": 18000,
    "delivery_cost": 110,
    "consumables_cost": 150,
    "promo_budget": 0,
    "stopwords": [
        "не перевіряв", "не проверял", "артефакти", "артефакты", "на запчастини",
        "на запчасти", "під ремонт", "под ремонт", "не включається", "не включается",
        "відвал", "отвал", "без повернень", "без возврата", "донор",
    ],
    "hide_risky": False,
    "market_schedule_enabled": False,
    "market_schedule_hour": 9,
    "market_min_listings": 100,
    "market_last_run": "",
    "store_lookup_enabled": False,
    "scan_browser": False,
    "sale_commission_pct": 0,
    "sale_commission_fixed": 0,
}


async def get_setting(key: str, default=None):
    from .models import Setting
    async with SessionLocal() as s:
        row = (await s.execute(select(Setting).where(Setting.key == key))).scalar_one_or_none()
        if row is None:
            return DEFAULT_SETTINGS.get(key, default)
        try:
            return json.loads(row.value)
        except Exception:
            return row.value


async def set_setting(key: str, value):
    from .models import Setting
    async with SessionLocal() as s:
        row = (await s.execute(select(Setting).where(Setting.key == key))).scalar_one_or_none()
        if row is None:
            s.add(Setting(key=key, value=json.dumps(value, ensure_ascii=False)))
        else:
            row.value = json.dumps(value, ensure_ascii=False)
        await s.commit()


async def all_settings() -> dict:
    from .models import Setting
    async with SessionLocal() as s:
        rows = (await s.execute(select(Setting))).scalars().all()
    data = dict(DEFAULT_SETTINGS)
    for r in rows:
        try:
            data[r.key] = json.loads(r.value)
        except Exception:
            data[r.key] = r.value
    return data


async def ensure_defaults():
    from .models import Setting
    async with SessionLocal() as s:
        rows = (await s.execute(select(Setting))).scalars().all()
        existing = {r.key for r in rows}
        for k, v in DEFAULT_SETTINGS.items():
            if k not in existing:
                s.add(Setting(key=k, value=json.dumps(v, ensure_ascii=False)))
        await s.commit()
