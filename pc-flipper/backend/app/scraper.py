"""Стійкий скрапер OLX + магазинні ціни + фонові scan-задачі.

- httpx + BeautifulSoup (основний режим), опціонально Playwright для рендеру.
- Ротація UA, людські паузи, retry на 403/429, пропуск битих сторінок.
- Дедуплікація по olx_id, чорний список продавців, безпечна зупинка.
"""
import asyncio
import json
import random
import re
from datetime import datetime, timedelta, timezone

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import select, func

from .db import SessionLocal, get_setting
from .events import bus
from .models import Listing, PcListing, StorePrice, BlacklistSeller
from .ai import ai, normalize_model, ref_price, heuristic_analyze
from .alerts import alert_gold

UAS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36 Edg/125.0.0.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0",
]
PROFILES = {
    "careful": {"page": (6.0, 11.0), "item": (2.5, 5.0)},
    "balanced": {"page": (3.0, 6.0), "item": (1.2, 2.6)},
    "fast": {"page": (1.0, 2.2), "item": (0.4, 0.9)},
}
CATEGORY_QUERIES = {
    "GPU": ["відеокарта rx 580", "відеокарта gtx 1060", "відеокарта gtx 1660", "відеокарта rtx 2060"],
    "CPU": ["ryzen 5 2600", "ryzen 5 3600", "i5 10400f", "процесор am4"],
    "Материнські плати": ["материнська плата b450", "материнська плата am4", "материнська h510"],
    "Комплекти": ["комплект am4", "комплект материнська процесор", "збірка ryzen комплект"],
    "RAM": ["ddr4 16gb", "оперативна пам'ять ddr4"],
    "SSD": ["ssd 480", "ssd 512 nvme", "ssd 1tb"],
    "Блоки живлення": ["блок живлення 600w", "блок живлення 500w"],
    "Корпуси": ["корпус скло", "корпус rgb atx"],
    "Охолодження": ["кулер am4 башня", "охолодження процесора"],
}

scan_state = {
    "components": {"running": False, "stage": "", "processed": 0, "total": 0, "found": 0, "started_at": None},
    "market": {"running": False, "stage": "", "processed": 0, "total": 0, "found": 0, "started_at": None},
}
cancel_events = {"components": asyncio.Event(), "market": asyncio.Event()}


def _headers():
    return {
        "User-Agent": random.choice(UAS),
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "uk-UA,uk;q=0.9,en-US;q=0.6",
        "Referer": "https://www.olx.ua/",
        "Connection": "keep-alive",
    }


async def _sleep_profile(kind: str):
    prof = PROFILES.get(await get_setting("scan_profile", "balanced"), PROFILES["balanced"])
    lo, hi = prof[kind]
    await asyncio.sleep(random.uniform(lo, hi))


async def _get(client: httpx.AsyncClient, url: str, **kw) -> httpx.Response | None:
    """GET з автопаузою на 403/429 і 3 спробами."""
    for attempt in range(3):
        try:
            r = await client.get(url, headers=_headers(), timeout=25, follow_redirects=True, **kw)
            if r.status_code in (403, 429):
                pause = 15 * (attempt + 1) + random.uniform(0, 5)
                await bus.emit({"type": "log", "level": "warn",
                                "msg": f"OLX {r.status_code} — антибан-пауза {pause:.0f} с"})
                await asyncio.sleep(pause)
                continue
            if r.status_code == 200:
                return r
            await bus.emit({"type": "log", "level": "warn", "msg": f"HTTP {r.status_code}: {url[:90]} — пропуск"})
            return None
        except Exception as e:
            await bus.emit({"type": "log", "level": "warn", "msg": f"Мережа: {str(e)[:100]} — пропуск"})
            await asyncio.sleep(2 + attempt * 3)
    return None


def _parse_prerendered(html: str) -> dict | None:
    m = re.search(r'window\.__PRERENDERED_STATE__\s*=\s*("(?:[^"\\]|\\.)*")', html)
    if not m:
        return None
    try:
        return json.loads(json.loads(m.group(1)))
    except Exception:
        return None


def _offer_from_api(o: dict) -> dict | None:
    try:
        price = 0
        for p in o.get("params", []):
            if p.get("key") == "price":
                price = float((p.get("value") or {}).get("value") or 0)
        photos = o.get("photos") or []
        photo = ""
        if photos:
            photo = (photos[0].get("link") or "").replace("{width}", "800").replace("{height}", "600")
        city = ((o.get("location") or {}).get("city") or {}).get("name", "")
        delivery = any("delivery" in str(a).lower() for a in (o.get("delivery") or {}).keys()) if isinstance(o.get("delivery"), dict) else False
        return {
            "olx_id": str(o.get("id")), "url": o.get("url", ""), "title": o.get("title", ""),
            "description": re.sub(r"<[^>]+>", " ", o.get("description", ""))[:4000],
            "price": price, "photo": photo, "city": city,
            "posted_at": o.get("created_time") or o.get("last_refresh_time"),
            "has_delivery": delivery,
            "seller_name": ((o.get("user") or {}).get("name") or ""),
        }
    except Exception:
        return None


async def olx_search(client, query: str, price_min: float, price_max: float,
                     delivery_only: bool, offset: int = 0, limit: int = 40) -> list[dict]:
    """Спочатку публічний JSON-API OLX, потім HTML-фолбек."""
    params = {
        "offset": offset, "limit": limit, "query": query,
        "filter_float_price:from": int(price_min or 0),
        "filter_float_price:to": int(price_max or 0),
        "sort_by": "created_at:desc",
    }
    if delivery_only:
        params["filter_enum_delivery"] = "olx_delivery"
    r = await _get(client, "https://www.olx.ua/api/v1/offers/", params=params)
    out: list[dict] = []
    if r is not None:
        try:
            for o in r.json().get("data", []):
                item = _offer_from_api(o)
                if item and item["price"] > 0:
                    out.append(item)
            if out:
                return out
        except Exception:
            pass
    # HTML fallback
    q = query.replace(" ", "-")
    url = (f"https://www.olx.ua/uk/list/q-{q}/?search%5Bfilter_float_price%3Afrom%5D={int(price_min or 0)}"
           f"&search%5Bfilter_float_price%3Ato%5D={int(price_max or 0)}&page={offset // limit + 1}")
    r = await _get(client, url)
    if r is None:
        return []
    state = _parse_prerendered(r.text)
    if state:
        try:
            ads = state.get("listing", {}).get("listing", {}).get("ads", [])
            for o in ads:
                item = _offer_from_api(o)
                if item and item["price"] > 0:
                    out.append(item)
            if out:
                return out
        except Exception:
            pass
    soup = BeautifulSoup(r.text, "lxml")
    for card in soup.select('div[data-cy="l-card"]'):
        try:
            a = card.select_one("a[href]")
            href = a["href"] if a else ""
            if href.startswith("/"):
                href = "https://www.olx.ua" + href
            idm = re.search(r"ID([A-Za-z0-9]+)\.html", href)
            price_el = card.select_one('[data-testid="ad-price"]')
            price = float(re.sub(r"[^\d.]", "", (price_el.get_text() if price_el else "").replace(" ", "").replace(",", ".")) or 0)
            img = card.select_one("img")
            if not idm or price <= 0:
                continue
            out.append({
                "olx_id": idm.group(1), "url": href.split("#")[0],
                "title": (card.select_one("h6, h4").get_text(strip=True) if card.select_one("h6, h4") else ""),
                "description": "", "price": price,
                "photo": (img.get("src") if img else "") or "",
                "city": "", "posted_at": None, "has_delivery": False, "seller_name": "",
            })
        except Exception:
            continue
    return out


async def enrich_detail(client, raw: dict) -> dict:
    """Детальний парсинг сторінки оголошення. Ніколи не кидає виняток назовні."""
    if not raw.get("url"):
        return raw
    r = await _get(client, raw["url"])
    if r is None:
        return raw
    try:
        state = _parse_prerendered(r.text)
        ad = (state or {}).get("ad", {}).get("ad") if state else None
        if ad:
            raw["description"] = re.sub(r"<[^>]+>", " ", ad.get("description", "") or raw.get("description", ""))[:4000]
            user = ad.get("user") or {}
            raw["seller_name"] = user.get("name") or raw.get("seller_name", "")
            raw["seller_since"] = str(user.get("created") or "")[:4]
            raw["has_delivery"] = raw.get("has_delivery") or bool(ad.get("delivery"))
        soup = BeautifulSoup(r.text, "lxml")
        if not raw.get("description"):
            d = soup.select_one('[data-cy="ad_description"]')
            if d:
                raw["description"] = d.get_text(" ", strip=True)[:4000]
        if not raw.get("seller_name"):
            s = soup.select_one('[data-testid="user-profile-user-name"], [data-cy="seller_card"] h4')
            if s:
                raw["seller_name"] = s.get_text(strip=True)
        txt = soup.get_text(" ", strip=True)
        if not raw.get("seller_since"):
            m = re.search(r"на OLX з (\w+ )?(\d{4})", txt)
            if m:
                raw["seller_since"] = m.group(2)
        if not raw.get("has_delivery"):
            raw["has_delivery"] = "OLX Доставка" in txt or "ОЛХ Доставка" in txt
        if not raw.get("photo"):
            img = soup.select_one('[data-cy="ad-photo-gallery"] img, img[data-testid="swiper-image"]')
            if img:
                raw["photo"] = img.get("src", "")
        m = re.search(r"(\d+)\s+оголошен", txt)
        if m:
            raw["seller_listings"] = int(m.group(1))
    except Exception as e:
        await bus.emit({"type": "log", "level": "warn", "msg": f"Бита сторінка {raw.get('olx_id')}: {str(e)[:80]} — збережено базові дані"})
    return raw


# ---------------- Магазинні ціни ----------------

async def get_store_price(model: str, category: str) -> float:
    """Кеш 24 год -> Hotline -> ручний довідник -> референс. Ніколи не блокує скан."""
    key = model.lower().strip()
    if not key:
        return 0
    async with SessionLocal() as s:
        row = (await s.execute(select(StorePrice).where(StorePrice.model_key == key))).scalar_one_or_none()
        if row and row.updated_at and datetime.now() - row.updated_at.replace(tzinfo=None) < timedelta(hours=24):
            return row.price
    price = 0.0
    source = "hotline"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await _get(client, "https://hotline.ua/sr/", params={"q": model})
            if r is not None:
                soup = BeautifulSoup(r.text, "lxml")
                prices = []
                for el in soup.select(".price__value, .price, [class*=price]"):
                    m = re.search(r"(\d[\d\s]{2,})", el.get_text())
                    if m:
                        v = float(m.group(1).replace(" ", ""))
                        if 100 < v < 200000:
                            prices.append(v)
                if prices:
                    prices.sort()
                    price = prices[len(prices) // 4]  # нижній квартиль ≈ вулична ціна
    except Exception:
        pass
    if not price:
        async with SessionLocal() as s:
            row = (await s.execute(select(StorePrice).where(StorePrice.model_key == key))).scalar_one_or_none()
            if row:
                price, source = row.price, row.source + " (кеш)"
    if not price:
        rp = ref_price(model)
        if rp and category in ("SSD", "Блоки живлення", "Корпуси", "RAM", "Охолодження"):
            price, source = round(rp * 1.45), "довідник"
    if price:
        async with SessionLocal() as s:
            row = (await s.execute(select(StorePrice).where(StorePrice.model_key == key))).scalar_one_or_none()
            if row:
                row.price, row.source, row.updated_at = price, source, datetime.now()
            else:
                s.add(StorePrice(model_key=key, name=model, category=category, price=price, source=source))
            await s.commit()
    return price


# ---------------- Scan engine ----------------

async def _emit_progress(kind: str, **kw):
    scan_state[kind].update(kw)
    await bus.emit({"type": "scan_progress", "kind": kind, **scan_state[kind]})


async def _blacklisted(seller: str) -> bool:
    if not seller:
        return False
    async with SessionLocal() as s:
        row = (await s.execute(select(BlacklistSeller).where(BlacklistSeller.name == seller))).scalar_one_or_none()
        return row is not None


async def run_component_scan(categories: list[str], queries: list[str], price_min: float,
                             price_max: float, delivery_only: bool, min_listings: int):
    kind = "components"
    if scan_state[kind]["running"]:
        await bus.emit({"type": "log", "level": "warn", "msg": "Скан комплектуючих уже виконується"})
        return
    cancel_events[kind].clear()
    await _emit_progress(kind, running=True, stage="Збір магазинів", processed=0, found=0,
                         total=min_listings, started_at=datetime.now(timezone.utc).isoformat())
    stopwords = await get_setting("stopwords", [])
    gold = await get_setting("gold_threshold", 9.0)
    seen_ids: set[str] = set()
    collected: list[dict] = []
    try:
        async with SessionLocal() as s:
            rows = (await s.execute(select(Listing.olx_id))).scalars().all()
            seen_ids = set(rows)
        query_list = list(queries) if queries else []
        if not query_list:
            for c in categories or list(CATEGORY_QUERIES):
                query_list += CATEGORY_QUERIES.get(c, [c])
        async with httpx.AsyncClient() as client:
            # Етап 1: кеш магазинних цін для цільових моделей
            for q in query_list[:8]:
                if cancel_events[kind].is_set():
                    break
                model = normalize_model(q)
                await get_store_price(model, "")
                await bus.emit({"type": "log", "msg": f"Магазинні ціни: {model} — кеш оновлено/перевірено"})
            # Етап 2: збір OLX
            await _emit_progress(kind, stage="Збір OLX")
            for q in query_list:
                if cancel_events[kind].is_set() or len(collected) >= min_listings:
                    break
                for offset in (0, 40, 80):
                    if cancel_events[kind].is_set() or len(collected) >= min_listings:
                        break
                    items = await olx_search(client, q, price_min, price_max, delivery_only, offset)
                    fresh = 0
                    for it in items:
                        if it["olx_id"] in seen_ids or await _blacklisted(it.get("seller_name", "")):
                            continue
                        seen_ids.add(it["olx_id"])
                        collected.append(it)
                        fresh += 1
                        if len(collected) >= min_listings:
                            break
                    await bus.emit({"type": "log", "msg": f"«{q}» стор.{offset//40+1}: +{fresh} (всього {len(collected)})"})
                    await _emit_progress(kind, total=max(min_listings, len(collected)))
                    if not items:
                        break
                    await _sleep_profile("page")
            if not collected:
                await bus.emit({"type": "log", "level": "warn",
                                "msg": "OLX не віддав оголошень (мережа/блок). Завантаж демо-дані в Налаштуваннях для тесту."})
            # Етап 3+4: деталі + ШІ
            await _emit_progress(kind, stage="Детальний парсинг описів", total=len(collected) or min_listings)
            batch_size = max(1, int(await get_setting("ai_batch_size", 5)))
            use_ai = await ai.configured()
            for i in range(0, len(collected), batch_size):
                if cancel_events[kind].is_set():
                    await bus.emit({"type": "log", "level": "warn", "msg": "Зупинка користувачем — зберігаємо знайдене"})
                    break
                batch = collected[i:i + batch_size]
                for raw in batch:
                    try:
                        await enrich_detail(client, raw)
                        await _sleep_profile("item")
                    except Exception as e:
                        await bus.emit({"type": "log", "level": "warn", "msg": f"Пропуск {raw.get('olx_id')}: {str(e)[:80]}"})
                await _emit_progress(kind, stage="ШІ-аналіз" if use_ai else "Аналіз (евристика)")
                # контекст ринку: медіана по нормалізованій моделі серед зібраних
                groups: dict[str, list[float]] = {}
                for it in collected:
                    groups.setdefault(normalize_model(it["title"]).lower(), []).append(it["price"])
                for raw in batch:
                    if cancel_events[kind].is_set():
                        break
                    try:
                        model = normalize_model(raw["title"])
                        prices = sorted(groups.get(model.lower(), [raw["price"]]))
                        clean = prices[:max(1, int(len(prices) * 0.8))]  # відкидаємо завищені
                        median = clean[len(clean) // 2] if clean else 0
                        top5 = clean[:5]
                        ctx = {"median": median, "top_avg": sum(top5) / len(top5) if top5 else 0,
                               "store_price": await get_store_price(model, "")}
                        analysis = await ai.analyze_listing(raw, ctx, stopwords)
                        await _save_listing(raw, analysis)
                        scan_state[kind]["found"] += 1
                        if analysis["score"] >= gold:
                            await bus.emit({"type": "alert", "level": "gold",
                                            "msg": f"🏆 Золотий лот {analysis['score']}/10: {raw['title'][:70]}",
                                            "listing_id": raw["olx_id"], "score": analysis["score"]})
                            await alert_gold({**raw, **analysis})
                    except Exception as e:
                        await bus.emit({"type": "log", "level": "error",
                                        "msg": f"Битий лот {raw.get('olx_id')}: {str(e)[:100]} — пропущено"})
                    scan_state[kind]["processed"] += 1
                    await _emit_progress(kind)
        await bus.emit({"type": "log", "level": "ok",
                        "msg": f"Скан завершено: збережено {scan_state[kind]['found']} лотів"})
    except Exception as e:
        await bus.emit({"type": "log", "level": "error", "msg": f"Критична помилка скану: {str(e)[:150]}"})
    finally:
        await _emit_progress(kind, running=False, stage="Завершено")
        await bus.emit({"type": "scan_done", "kind": kind})


async def _save_listing(raw: dict, a: dict):
    async with SessionLocal() as s:
        row = (await s.execute(select(Listing).where(Listing.olx_id == raw["olx_id"]))).scalar_one_or_none()
        if row is None:
            row = Listing(olx_id=raw["olx_id"])
            s.add(row)
        posted = raw.get("posted_at")
        if isinstance(posted, str):
            try:
                posted = datetime.fromisoformat(posted.replace("Z", "+00:00")).replace(tzinfo=None)
            except Exception:
                posted = None
        row.url = raw.get("url", "")
        row.title = raw.get("title", "")
        row.description = raw.get("description", "")
        row.price = raw.get("price", 0)
        row.photo = raw.get("photo", "")
        row.city = raw.get("city", "")
        row.posted_at = posted or row.posted_at or datetime.now()
        row.seller_name = raw.get("seller_name", "")
        row.seller_since = str(raw.get("seller_since", ""))
        row.seller_listings = int(raw.get("seller_listings") or 0)
        row.seller_rating = float(raw.get("seller_rating") or 0)
        row.has_delivery = bool(raw.get("has_delivery"))
        row.category = a["detected_category"]
        row.normalized_model = a["normalized_model"]
        row.is_bundle = a["is_bundle"]
        row.bundle_items = a["bundle_items"]
        row.bundle_separate_value = a["bundle_separate_value"]
        row.condition_analysis = a["condition_analysis"]
        row.red_flags = a["red_flags"]
        row.green_flags = a["green_flags"]
        row.score = a["score"]
        row.score_breakdown = a["score_breakdown"]
        row.ai_summary = a["ai_summary"]
        row.target_bargain_price = a["target_bargain_price"]
        row.market_median = a["market_median"]
        row.market_top_avg = a["market_top_avg"]
        row.store_price = a["store_price"]
        row.discount_pct = a["discount_pct"]
        row.source = raw.get("source", "olx")
        await s.commit()


def stop_scan(kind: str):
    cancel_events[kind].set()


# ---------------- Ринок готових ПК ----------------

async def run_market_scan(min_listings: int, price_min: float, price_max: float):
    kind = "market"
    if scan_state[kind]["running"]:
        return
    cancel_events[kind].clear()
    await _emit_progress(kind, running=True, stage="Збір OLX (готові ПК)", processed=0, found=0,
                         total=min_listings, started_at=datetime.now(timezone.utc).isoformat())
    now = datetime.now()
    queries = ["ігровий пк", "игровой пк", "комп'ютер ігровий", "пк геймерський"]
    seen_now: set[str] = set()
    try:
        async with httpx.AsyncClient() as client:
            collected: list[dict] = []
            known: set[str] = set()
            async with SessionLocal() as s:
                known = set((await s.execute(select(PcListing.olx_id))).scalars().all())
            for q in queries:
                if cancel_events[kind].is_set() or len(collected) >= min_listings:
                    break
                for offset in (0, 40, 80):
                    items = await olx_search(client, q, price_min, price_max, False, offset)
                    for it in items:
                        if it["olx_id"] in seen_now:
                            continue
                        seen_now.add(it["olx_id"])
                        if it["olx_id"] not in known:
                            collected.append(it)
                        else:
                            await _touch_pc(it, now)
                    await bus.emit({"type": "log", "msg": f"Ринок ПК «{q}»: snapshot {len(seen_now)} оголошень"})
                    await _emit_progress(kind, total=max(min_listings, len(seen_now)))
                    if not items or len(collected) >= min_listings:
                        break
                    await _sleep_profile("page")
            await _emit_progress(kind, stage="ШІ-екстракція конфігурацій", total=len(collected) or min_listings)
            for raw in collected:
                if cancel_events[kind].is_set():
                    break
                try:
                    await enrich_detail(client, raw)
                    cfg = await ai.extract_pc(raw)
                    async with SessionLocal() as s:
                        s.add(PcListing(
                            olx_id=raw["olx_id"], url=raw.get("url", ""), title=raw.get("title", ""),
                            description=raw.get("description", ""), price=raw.get("price", 0),
                            photo=raw.get("photo", ""), city=raw.get("city", ""),
                            gpu=cfg.get("gpu", ""), cpu=cfg.get("cpu", ""), platform=cfg.get("platform", "Інше"),
                            ram=cfg.get("ram", ""), ssd=cfg.get("ssd", ""), rgb_case=bool(cfg.get("rgb_case")),
                            first_seen=now, last_seen=now, price_history=[{"date": now.isoformat(), "price": raw.get("price", 0)}],
                            status="active", source="olx"))
                        await s.commit()
                    scan_state[kind]["found"] += 1
                    await _sleep_profile("item")
                except Exception as e:
                    await bus.emit({"type": "log", "level": "warn", "msg": f"ПК {raw.get('olx_id')}: {str(e)[:80]} — пропуск"})
                scan_state[kind]["processed"] += 1
                await _emit_progress(kind)
        await refresh_market_statuses(seen_now)
        await bus.emit({"type": "log", "level": "ok", "msg": f"Зліпок ринку ПК завершено: {len(seen_now)} активних, {scan_state[kind]['found']} нових"})
    except Exception as e:
        await bus.emit({"type": "log", "level": "error", "msg": f"Помилка ринку ПК: {str(e)[:150]}"})
    finally:
        await _emit_progress(kind, running=False, stage="Завершено")
        await bus.emit({"type": "scan_done", "kind": kind})


async def _touch_pc(raw: dict, now: datetime):
    async with SessionLocal() as s:
        row = (await s.execute(select(PcListing).where(PcListing.olx_id == raw["olx_id"]))).scalar_one_or_none()
        if row is None:
            return
        row.last_seen = now
        if raw.get("price") and row.price and abs(raw["price"] - row.price) > 1:
            hist = list(row.price_history or [])
            if raw["price"] < row.price:
                row.price_drops += 1
            hist.append({"date": now.isoformat(), "price": raw["price"]})
            row.price_history = hist
            row.price = raw["price"]
        await s.commit()


async def refresh_market_statuses(seen_now: set[str] | None = None):
    """Оголошення зникло 1–7 днів -> ймовірно продано (швидко); 15+ днів або знижки ціни -> неліквід."""
    now = datetime.now()
    async with SessionLocal() as s:
        rows = (await s.execute(select(PcListing))).scalars().all()
        for row in rows:
            first = row.first_seen.replace(tzinfo=None) if row.first_seen else now
            last = row.last_seen.replace(tzinfo=None) if row.last_seen else now
            age = max(0.0, (last - first).total_seconds() / 86400)
            row.days_on_market = round(age, 1)
            gone = seen_now is not None and row.olx_id not in seen_now and (now - last).total_seconds() > 86400
            if row.status in ("sold_fast", "sold_slow", "stale"):
                continue
            if gone:
                if 1 <= age <= 7 and row.price_drops == 0:
                    row.status, row.days_to_sell = "sold_fast", round(age, 1)
                elif age >= 15 or row.price_drops >= 2:
                    row.status = "stale"
                else:
                    row.status, row.days_to_sell = "sold_slow", round(age, 1)
            elif row.price_drops >= 2 or age >= 15:
                row.status = "stale"
            elif row.price_drops > 0:
                row.status = "price_dropped"
            else:
                row.status = "active"
        await s.commit()
