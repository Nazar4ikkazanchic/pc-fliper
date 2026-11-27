"""PC Flipper CRM & AI Sniper — FastAPI backend (LAN 0.0.0.0)."""
import asyncio
import base64
import io
import json
import socket
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import select, func

from .db import init_db, SessionLocal, all_settings, set_setting, get_setting
from .models import Listing, PcListing, StorePrice, Build, BlacklistSeller
from .events import bus
from .ai import ai
from .alerts import send_telegram
from . import scraper, builder
from .demo import seed_demo

_tasks: set[asyncio.Task] = set()


def spawn(coro):
    t = asyncio.create_task(coro)
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    async with SessionLocal() as s:
        n = (await s.execute(select(func.count(Listing.id)))).scalar()
    if n == 0:
        await seed_demo()
        await bus.emit({"type": "log", "msg": "Порожня база — автоматично завантажено демо-дані"})
    yield


app = FastAPI(title="PC Flipper CRM & AI Sniper", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    bus.clients.add(ws)
    try:
        await ws.send_text(json.dumps({"type": "history", "logs": bus.history[-60:]}, ensure_ascii=False, default=str))
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        bus.clients.discard(ws)


def listing_dict(l: Listing) -> dict:
    return {
        "id": l.id, "olx_id": l.olx_id, "url": l.url, "title": l.title, "description": l.description,
        "price": l.price, "photo": l.photo, "city": l.city,
        "posted_at": l.posted_at.isoformat() if l.posted_at else None,
        "seller_name": l.seller_name, "seller_since": l.seller_since, "seller_listings": l.seller_listings,
        "seller_rating": l.seller_rating, "has_delivery": l.has_delivery,
        "category": l.category, "normalized_model": l.normalized_model, "is_bundle": l.is_bundle,
        "bundle_items": l.bundle_items, "bundle_separate_value": l.bundle_separate_value,
        "condition_analysis": l.condition_analysis, "red_flags": l.red_flags, "green_flags": l.green_flags,
        "score": l.score, "score_breakdown": l.score_breakdown, "ai_summary": l.ai_summary,
        "target_bargain_price": l.target_bargain_price, "market_median": l.market_median,
        "market_top_avg": l.market_top_avg, "store_price": l.store_price, "discount_pct": l.discount_pct,
        "source": l.source, "blacklisted": l.blacklisted,
    }


def pc_dict(p: PcListing) -> dict:
    return {
        "id": p.id, "olx_id": p.olx_id, "url": p.url, "title": p.title, "price": p.price,
        "city": p.city, "gpu": p.gpu, "cpu": p.cpu, "platform": p.platform, "ram": p.ram,
        "ssd": p.ssd, "rgb_case": p.rgb_case,
        "first_seen": p.first_seen.isoformat() if p.first_seen else None,
        "last_seen": p.last_seen.isoformat() if p.last_seen else None,
        "price_history": p.price_history, "price_drops": p.price_drops, "status": p.status,
        "days_on_market": p.days_on_market, "days_to_sell": p.days_to_sell, "source": p.source,
    }


def build_dict(b: Build) -> dict:
    return {
        "id": b.id, "name": b.name, "status": b.status, "parts": b.parts,
        "delivery_cost": b.delivery_cost, "consumables": b.consumables, "promo": b.promo,
        "sale_price_est": b.sale_price_est, "sale_days_est": b.sale_days_est,
        "net_profit": b.net_profit, "roi": b.roi, "score": b.score, "compatibility": b.compatibility,
        "actual_costs": b.actual_costs, "actual_sale": b.actual_sale,
        "created_at": b.created_at.isoformat() if b.created_at else None,
        "sold_at": b.sold_at.isoformat() if b.sold_at else None,
    }


# ---------------- Settings ----------------

@app.get("/api/settings")
async def get_settings():
    return await all_settings()


class SettingsPatch(BaseModel):
    data: dict


@app.put("/api/settings")
async def patch_settings(p: SettingsPatch):
    for k, v in p.data.items():
        await set_setting(k, v)
    return await all_settings()


@app.post("/api/settings/test-ai")
async def test_ai():
    ok, msg = await ai.test_connection()
    return {"ok": ok, "msg": msg}


@app.post("/api/settings/test-telegram")
async def test_telegram():
    ok, msg = await send_telegram("✅ PC Flipper: тестове повідомлення. Бот працює!")
    return {"ok": ok, "msg": msg}


@app.get("/api/settings/network")
async def network_info():
    ip = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
    except Exception:
        pass
    port = 5173
    url = f"http://{ip}:{port}"
    qr = ""
    try:
        import qrcode
        img = qrcode.make(url)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        qr = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:
        pass
    return {"ip": ip, "port": port, "url": url, "qr": qr}


@app.post("/api/demo")
async def load_demo(force: bool = False):
    return await seed_demo(force=force)


# ---------------- Listings ----------------

@app.get("/api/listings")
async def get_listings(category: str = "", sort: str = "score", hide_risky: bool = False,
                       q: str = "", limit: int = 500):
    async with SessionLocal() as s:
        stmt = select(Listing).where(Listing.blacklisted == False)  # noqa: E712
        if category and category != "Усі":
            if category == "Комплекти":
                stmt = stmt.where(Listing.is_bundle == True)  # noqa: E712
            else:
                stmt = stmt.where(Listing.category == category, Listing.is_bundle == False)  # noqa: E712
        if hide_risky:
            stmt = stmt.where(Listing.score >= 5.0)
        if q:
            stmt = stmt.where(Listing.title.ilike(f"%{q}%"))
        order = {"score": Listing.score.desc(), "discount": Listing.discount_pct.desc(),
                 "new": Listing.posted_at.desc(), "price_asc": Listing.price.asc(),
                 "price_desc": Listing.price.desc()}.get(sort, Listing.score.desc())
        rows = (await s.execute(stmt.order_by(order).limit(limit))).scalars().all()
    return [listing_dict(l) for l in rows]


class BlacklistReq(BaseModel):
    mode: str = "listing"   # listing | seller


@app.post("/api/listings/{lid}/blacklist")
async def blacklist_listing(lid: int, req: BlacklistReq):
    async with SessionLocal() as s:
        l = (await s.execute(select(Listing).where(Listing.id == lid))).scalar_one_or_none()
        if not l:
            raise HTTPException(404, "Лот не знайдено")
        if req.mode == "seller" and l.seller_name:
            exists = (await s.execute(select(BlacklistSeller).where(BlacklistSeller.name == l.seller_name))).scalar_one_or_none()
            if not exists:
                s.add(BlacklistSeller(name=l.seller_name))
            rows = (await s.execute(select(Listing).where(Listing.seller_name == l.seller_name))).scalars().all()
            for r in rows:
                r.blacklisted = True
        else:
            l.blacklisted = True
        await s.commit()
    return {"ok": True}


@app.get("/api/blacklist")
async def get_blacklist():
    async with SessionLocal() as s:
        rows = (await s.execute(select(BlacklistSeller))).scalars().all()
    return [{"id": r.id, "name": r.name, "added_at": r.added_at.isoformat()} for r in rows]


@app.delete("/api/blacklist/{bid}")
async def remove_blacklist(bid: int):
    async with SessionLocal() as s:
        row = (await s.execute(select(BlacklistSeller).where(BlacklistSeller.id == bid))).scalar_one_or_none()
        if row:
            rows = (await s.execute(select(Listing).where(Listing.seller_name == row.name))).scalars().all()
            for r in rows:
                r.blacklisted = False
            await s.delete(row)
            await s.commit()
    return {"ok": True}


@app.get("/api/listings/{lid}/killer")
async def killer_phrase(lid: int, kind: str = "aggressive"):
    async with SessionLocal() as s:
        l = (await s.execute(select(Listing).where(Listing.id == lid))).scalar_one_or_none()
    if not l:
        raise HTTPException(404)
    d = listing_dict(l)
    model = d["normalized_model"] or d["title"]
    bargain = int(d["target_bargain_price"] or d["price"] * 0.9)
    median = int(d["market_median"] or 0)
    if kind == "aggressive":
        arg = (d["red_flags"][0] if d["red_flags"] else
               f"середня ціна на ринку нижча, ніж у більшості продавців")
        text = (f"Вітаю! Цікавить {model}. Бачу нюанс: {arg}. "
                f"Такі лоти на ринку йдуть ближче до {bargain} грн. "
                f"Готовий оформити OLX Доставку сьогодні за {bargain} грн — без зайвих питань і повернень. Домовимось? 🤝")
    elif kind == "tests":
        text = (f"Доброго дня! Розглядаю {model} для купівлі. "
                f"Скиньте, будь ласка, свіже відео тесту FurMark або AIDA64 (10-15 хв) з температурами, "
                f"бажано з датою на екрані чи серійником на кадрі. Якщо все ок — одразу оформлю OLX Доставку.")
    elif kind == "fast":
        text = (f"Доброго дня! Готовий викупити {model} сьогодні за {int(d['price'])} грн. "
                f"Оформлю OLX Доставку прямо зараз, оплата одразу. Актуально?")
    else:  # ai
        text = await ai.killer_message(d)
        if not text:
            weak = ", ".join(d["red_flags"][:2]) if d["red_flags"] else "хочу уточнити стан"
            strong = d["green_flags"][0] if d["green_flags"] else "цікава пропозиція"
            text = (f"Вітаю! Побачив ваше оголошення по {model} — {strong}. "
                    f"Але {weak}, тому пропоную {bargain} грн з швидким оформленням OLX Доставки сьогодні. "
                    f"Якщо є тести — готовий розглянути й вашу ціну. Що скажете?")
    return {"text": text}


# ---------------- Scan ----------------

class ComponentScanReq(BaseModel):
    categories: list[str] = []
    queries: list[str] = []
    price_min: float = 0
    price_max: float = 0
    delivery_only: bool = False
    min_listings: int = 120


@app.post("/api/scan/components")
async def start_component_scan(req: ComponentScanReq):
    if scraper.scan_state["components"]["running"]:
        return {"ok": False, "msg": "Скан уже виконується"}
    await set_setting("scan_min_listings", req.min_listings)
    spawn(scraper.run_component_scan(req.categories, req.queries, req.price_min, req.price_max,
                                     req.delivery_only, max(50, min(300, req.min_listings))))
    return {"ok": True}


class MarketScanReq(BaseModel):
    min_listings: int = 100
    price_min: float = 7000
    price_max: float = 18000


@app.post("/api/scan/market")
async def start_market_scan(req: MarketScanReq):
    if scraper.scan_state["market"]["running"]:
        return {"ok": False, "msg": "Скан уже виконується"}
    spawn(scraper.run_market_scan(req.min_listings, req.price_min, req.price_max))
    return {"ok": True}


@app.post("/api/scan/{kind}/stop")
async def stop_scan(kind: str):
    if kind not in scraper.cancel_events:
        raise HTTPException(404)
    scraper.stop_scan(kind)
    return {"ok": True}


@app.get("/api/scan/status")
async def scan_status():
    return scraper.scan_state


# ---------------- Market ----------------

@app.get("/api/market/listings")
async def market_listings():
    async with SessionLocal() as s:
        rows = (await s.execute(select(PcListing).order_by(PcListing.last_seen.desc()))).scalars().all()
    return [pc_dict(p) for p in rows]


@app.post("/api/market/refresh")
async def market_refresh():
    await scraper.refresh_market_statuses()
    return {"ok": True}


@app.get("/api/market/analytics")
async def market_analytics():
    async with SessionLocal() as s:
        rows = (await s.execute(select(PcListing))).scalars().all()
    sold = [p for p in rows if p.status in ("sold_fast", "sold_slow")]
    combos: dict[str, dict] = {}
    for p in sold:
        key = f"{p.cpu} + {p.gpu}".strip(" +")
        if not key:
            continue
        c = combos.setdefault(key, {"combo": key, "count": 0, "days": 0.0, "price": 0.0})
        c["count"] += 1
        c["days"] += p.days_to_sell or 3
        c["price"] += p.price
    top = sorted(
        [{"combo": c["combo"], "count": c["count"], "avg_days": round(c["days"] / c["count"], 1),
          "avg_price": round(c["price"] / c["count"])} for c in combos.values()],
        key=lambda x: (x["avg_days"], -x["count"]))[:10]
    segments = [("7-9 тис", 7000, 9000), ("9-12 тис", 9000, 12000),
                ("12-15 тис", 12000, 15000), ("15-18 тис", 15000, 18000), ("18+ тис", 18000, 10**9)]
    seg_stats = []
    for label, lo, hi in segments:
        group = [p for p in sold if lo <= p.price < hi]
        seg_stats.append({"segment": label,
                          "avg_days": round(sum(p.days_to_sell or 3 for p in group) / len(group), 1) if group else 0,
                          "sold": len(group),
                          "active": sum(1 for p in rows if p.status in ("active", "price_dropped") and lo <= p.price < hi)})
    platforms: dict[str, dict] = {}
    for p in rows:
        pl = platforms.setdefault(p.platform or "Інше", {"platform": p.platform or "Інше", "sold": 0, "active": 0, "days": 0.0})
        if p.status in ("sold_fast", "sold_slow"):
            pl["sold"] += 1
            pl["days"] += p.days_to_sell or 3
        elif p.status in ("active", "price_dropped"):
            pl["active"] += 1
    plat_stats = [{"platform": v["platform"], "sold": v["sold"], "active": v["active"],
                   "avg_days": round(v["days"] / v["sold"], 1) if v["sold"] else 0} for v in platforms.values()]
    gpus: dict[str, dict] = {}
    for p in rows:
        g = gpus.setdefault(p.gpu or "?", {"gpu": p.gpu or "?", "sold": 0, "days": 0.0})
        if p.status in ("sold_fast", "sold_slow"):
            g["sold"] += 1
            g["days"] += p.days_to_sell or 3
    gpu_stats = sorted([{"gpu": v["gpu"], "sold": v["sold"],
                         "avg_days": round(v["days"] / v["sold"], 1) if v["sold"] else 0}
                        for v in gpus.values() if v["sold"]], key=lambda x: -x["sold"])[:8]
    return {"top_combos": top, "segments": seg_stats, "platforms": plat_stats, "gpus": gpu_stats,
            "total": len(rows), "sold": len(sold),
            "stale": sum(1 for p in rows if p.status == "stale")}


# ---------------- Store prices ----------------

@app.get("/api/store-prices")
async def store_prices():
    async with SessionLocal() as s:
        rows = (await s.execute(select(StorePrice).order_by(StorePrice.category))).scalars().all()
    return [{"id": r.id, "model_key": r.model_key, "name": r.name, "category": r.category,
             "price": r.price, "source": r.source,
             "updated_at": r.updated_at.isoformat() if r.updated_at else None} for r in rows]


class StorePriceReq(BaseModel):
    model_key: str
    name: str = ""
    category: str = ""
    price: float = 0


@app.post("/api/store-prices")
async def add_store_price(req: StorePriceReq):
    async with SessionLocal() as s:
        row = (await s.execute(select(StorePrice).where(StorePrice.model_key == req.model_key.lower()))).scalar_one_or_none()
        if row:
            row.name, row.category, row.price, row.source, row.updated_at = req.name, req.category, req.price, "manual", datetime.now()
        else:
            s.add(StorePrice(model_key=req.model_key.lower(), name=req.name or req.model_key,
                             category=req.category, price=req.price, source="manual"))
        await s.commit()
    return {"ok": True}


@app.put("/api/store-prices/{pid}")
async def update_store_price(pid: int, req: StorePriceReq):
    async with SessionLocal() as s:
        row = (await s.execute(select(StorePrice).where(StorePrice.id == pid))).scalar_one_or_none()
        if not row:
            raise HTTPException(404)
        row.name, row.category, row.price, row.source, row.updated_at = req.name, req.category, req.price, "manual", datetime.now()
        await s.commit()
    return {"ok": True}


@app.delete("/api/store-prices/{pid}")
async def delete_store_price(pid: int):
    async with SessionLocal() as s:
        row = (await s.execute(select(StorePrice).where(StorePrice.id == pid))).scalar_one_or_none()
        if row:
            await s.delete(row)
            await s.commit()
    return {"ok": True}


# ---------------- Builder ----------------

class BuilderCheckReq(BaseModel):
    parts: list[dict] = []
    promo: float = 0
    sale_override: float = 0


@app.post("/api/builder/check")
async def builder_check(req: BuilderCheckReq):
    return await builder.compute_financials(req.parts, req.promo, req.sale_override)


class AutoBuildReq(BaseModel):
    budget: float = 9500


@app.post("/api/builder/auto")
async def builder_auto(req: AutoBuildReq):
    return await builder.auto_build(req.budget)


# ---------------- Builds ----------------

class BuildReq(BaseModel):
    name: str = "Нова збірка"
    status: str = "draft"
    parts: list[dict] = []
    delivery_cost: float = 0
    consumables: float = 150
    promo: float = 0
    sale_price_est: float = 0
    sale_days_est: float = 0
    net_profit: float = 0
    roi: float = 0
    score: float = 0
    compatibility: list[dict] = []
    actual_costs: list[dict] = []
    actual_sale: float = 0


@app.get("/api/builds")
async def get_builds():
    async with SessionLocal() as s:
        rows = (await s.execute(select(Build).order_by(Build.created_at.desc()))).scalars().all()
    return [build_dict(b) for b in rows]


@app.post("/api/builds")
async def create_build(req: BuildReq):
    async with SessionLocal() as s:
        b = Build(**req.model_dump())
        if b.status == "sold" and not b.sold_at:
            b.sold_at = datetime.now()
        s.add(b)
        await s.commit()
        await s.refresh(b)
    return build_dict(b)


@app.put("/api/builds/{bid}")
async def update_build(bid: int, req: BuildReq):
    async with SessionLocal() as s:
        b = (await s.execute(select(Build).where(Build.id == bid))).scalar_one_or_none()
        if not b:
            raise HTTPException(404)
        for k, v in req.model_dump().items():
            setattr(b, k, v)
        if b.status == "sold" and not b.sold_at:
            b.sold_at = datetime.now()
        if b.status != "sold":
            b.sold_at = None
        await s.commit()
        await s.refresh(b)
    return build_dict(b)


@app.delete("/api/builds/{bid}")
async def delete_build(bid: int):
    async with SessionLocal() as s:
        b = (await s.execute(select(Build).where(Build.id == bid))).scalar_one_or_none()
        if b:
            await s.delete(b)
            await s.commit()
    return {"ok": True}


# ---------------- Dashboard ----------------

@app.get("/api/dashboard")
async def dashboard():
    st = await all_settings()
    async with SessionLocal() as s:
        listings_n = (await s.execute(select(func.count(Listing.id)).where(Listing.blacklisted == False))).scalar()  # noqa: E712
        gold_n = (await s.execute(select(func.count(Listing.id)).where(
            Listing.score >= st["gold_threshold"], Listing.blacklisted == False))).scalar()  # noqa: E712
        hot = (await s.execute(select(Listing).where(Listing.blacklisted == False)  # noqa: E712
                               .order_by(Listing.score.desc()).limit(5))).scalars().all()
        builds = (await s.execute(select(Build))).scalars().all()
    active = [b for b in builds if b.status not in ("sold", "draft")]
    in_builds = sum(
        (sum(c.get("amount", 0) for c in b.actual_costs) if b.actual_costs
         else sum(p.get("price", 0) for p in b.parts) + b.delivery_cost + b.consumables + b.promo)
        for b in active)
    month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    realized = []
    for b in builds:
        if b.status == "sold" and b.actual_sale:
            cost = sum(c.get("amount", 0) for c in b.actual_costs)
            profit = b.actual_sale - cost
            realized.append({"date": (b.sold_at or b.created_at).isoformat(), "profit": profit, "name": b.name})
    realized.sort(key=lambda x: x["date"])
    month_profit = sum(r["profit"] for r in realized if r["date"] >= month_start.isoformat())
    total_profit = sum(r["profit"] for r in realized)
    capital_now = st["capital_start"] + total_profit
    history = [{"date": (datetime.now() - timedelta(days=30)).isoformat()[:10], "capital": st["capital_start"]}]
    running = st["capital_start"]
    for r in realized:
        running += r["profit"]
        history.append({"date": r["date"][:10], "capital": round(running)})
    history.append({"date": datetime.now().isoformat()[:10], "capital": round(running)})
    market = await market_analytics()
    return {
        "capital_start": st["capital_start"], "capital_goal": st["capital_goal"],
        "capital_now": round(capital_now), "free_cash": round(capital_now - in_builds),
        "in_builds": round(in_builds), "month_profit": round(month_profit),
        "gold_count": gold_n, "gold_threshold": st["gold_threshold"],
        "listings_count": listings_n, "hot": [listing_dict(l) for l in hot],
        "top_combos": market["top_combos"][:3],
        "capital_history": history,
        "scan": scraper.scan_state,
        "ai_provider": st["ai_provider"], "ai_configured": bool(st["ai_api_key"]),
    }


@app.get("/api/health")
async def health():
    return {"ok": True, "app": "PC Flipper CRM & AI Sniper"}


# Роздача зібраного фронтенду (для доступу з телефона одним сервером)
_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=_dist, html=True), name="frontend")
