"""Моделі SQLite: лоти комплектуючих, ринок готових ПК, збірки, довідник цін, чорні списки."""
from datetime import datetime, timezone

from sqlalchemy import String, Integer, Float, Boolean, Text, DateTime, JSON
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def utcnow():
    return datetime.now(timezone.utc)


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="null")


class Listing(Base):
    """Оголошення комплектуючих (OLX або демо)."""
    __tablename__ = "listings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    olx_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    url: Mapped[str] = mapped_column(Text, default="")
    title: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    price: Mapped[float] = mapped_column(Float, default=0)
    photo: Mapped[str] = mapped_column(Text, default="")
    city: Mapped[str] = mapped_column(String(120), default="")
    posted_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    seller_name: Mapped[str] = mapped_column(String(160), default="")
    seller_since: Mapped[str] = mapped_column(String(40), default="")
    seller_listings: Mapped[int] = mapped_column(Integer, default=0)
    seller_rating: Mapped[float] = mapped_column(Float, default=0)
    has_delivery: Mapped[bool] = mapped_column(Boolean, default=False)

    category: Mapped[str] = mapped_column(String(40), default="Інше", index=True)
    normalized_model: Mapped[str] = mapped_column(String(200), default="")
    is_bundle: Mapped[bool] = mapped_column(Boolean, default=False)
    bundle_items: Mapped[list] = mapped_column(JSON, default=list)
    bundle_separate_value: Mapped[float] = mapped_column(Float, default=0)
    condition_analysis: Mapped[str] = mapped_column(Text, default="")
    red_flags: Mapped[list] = mapped_column(JSON, default=list)
    green_flags: Mapped[list] = mapped_column(JSON, default=list)
    score: Mapped[float] = mapped_column(Float, default=0, index=True)
    score_breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    ai_summary: Mapped[str] = mapped_column(Text, default="")
    analysis_mode: Mapped[str] = mapped_column(String(20), default="heuristic")
    target_bargain_price: Mapped[float] = mapped_column(Float, default=0)

    market_median: Mapped[float] = mapped_column(Float, default=0)
    market_top_avg: Mapped[float] = mapped_column(Float, default=0)
    store_price: Mapped[float] = mapped_column(Float, default=0)
    discount_pct: Mapped[float] = mapped_column(Float, default=0)

    source: Mapped[str] = mapped_column(String(20), default="olx")
    blacklisted: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class PcListing(Base):
    """Зліпки ринку готових ПК."""
    __tablename__ = "pc_listings"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    olx_id: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    url: Mapped[str] = mapped_column(Text, default="")
    title: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    price: Mapped[float] = mapped_column(Float, default=0)
    photo: Mapped[str] = mapped_column(Text, default="")
    city: Mapped[str] = mapped_column(String(120), default="")
    gpu: Mapped[str] = mapped_column(String(120), default="")
    cpu: Mapped[str] = mapped_column(String(120), default="")
    platform: Mapped[str] = mapped_column(String(40), default="")   # AM4 | Xeon | Intel | Інше
    ram: Mapped[str] = mapped_column(String(60), default="")
    ssd: Mapped[str] = mapped_column(String(60), default="")
    rgb_case: Mapped[bool] = mapped_column(Boolean, default=False)
    first_seen: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    price_history: Mapped[list] = mapped_column(JSON, default=list)  # [{date, price}]
    price_drops: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(30), default="active", index=True)
    # active | sold_fast | sold_slow | price_dropped | stale
    days_on_market: Mapped[float] = mapped_column(Float, default=0)
    days_to_sell: Mapped[float] = mapped_column(Float, default=0)
    source: Mapped[str] = mapped_column(String(20), default="olx")
    missed_count: Mapped[int] = mapped_column(Integer, default=0)
    last_snapshot: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    relisted: Mapped[bool] = mapped_column(Boolean, default=False)


class MarketSnapshot(Base):
    __tablename__ = "market_snapshots"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    complete: Mapped[bool] = mapped_column(Boolean, default=False)
    count: Mapped[int] = mapped_column(Integer, default=0)
    price_min: Mapped[float] = mapped_column(Float, default=0)
    price_max: Mapped[float] = mapped_column(Float, default=0)


class StorePrice(Base):
    """Довідник/кеш магазинних цін (Hotline/Rozetka/Telemart + ручні)."""
    __tablename__ = "store_prices"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_key: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    category: Mapped[str] = mapped_column(String(40), default="")
    price: Mapped[float] = mapped_column(Float, default=0)
    source: Mapped[str] = mapped_column(String(60), default="manual")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Build(Base):
    """Збірка ПК у конструкторі / трекері фінансів."""
    __tablename__ = "builds"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(160), default="Нова збірка")
    status: Mapped[str] = mapped_column(String(30), default="draft")
    # draft | purchasing | assembling | on_sale | shipping | sold
    parts: Mapped[list] = mapped_column(JSON, default=list)
    # [{slot, name, price, listing_id?, seller, url?, is_new?}]
    delivery_cost: Mapped[float] = mapped_column(Float, default=0)
    consumables: Mapped[float] = mapped_column(Float, default=150)
    promo: Mapped[float] = mapped_column(Float, default=0)
    sale_price_est: Mapped[float] = mapped_column(Float, default=0)
    sale_days_est: Mapped[float] = mapped_column(Float, default=0)
    net_profit: Mapped[float] = mapped_column(Float, default=0)
    roi: Mapped[float] = mapped_column(Float, default=0)
    score: Mapped[float] = mapped_column(Float, default=0)
    compatibility: Mapped[list] = mapped_column(JSON, default=list)
    actual_costs: Mapped[list] = mapped_column(JSON, default=list)  # [{name, amount, kind}]
    actual_sale: Mapped[float] = mapped_column(Float, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    sold_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="manual")


class BlacklistSeller(Base):
    __tablename__ = "blacklist_sellers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    added_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class BlacklistListing(Base):
    __tablename__ = "blacklist_listings"
    olx_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    added_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
