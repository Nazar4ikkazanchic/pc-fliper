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
from sqlalchemy import select, func, delete

from .db import SessionLocal, get_setting
from .events import bus
from .models import Listing, PcListing, StorePrice, BlacklistSeller, BlacklistListing, MarketSnapshot
from .ai import ai, normalize_model, ref_price, heuristic_analyze, detect_category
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
running_tasks: dict[str, asyncio.Task] = {}
blocked_until: dict[str, float] = {}

class SearchUnavailable(RuntimeError):
    pass

async def has_real_data():
    async with SessionLocal() as s:
        return bool((await s.execute(select(Listing.id).where(Listing.source != 'demo').limit(1))).first() or
                    (await s.execute(select(Build.id).where(Build.source != 'demo').limit(1))).first())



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
    remaining = random.uniform(lo, hi)
    while remaining > 0:
        chunk = min(remaining, 0.25)
        await asyncio.sleep(chunk)
        remaining -= chunk


async def _get(client: httpx.AsyncClient, url: str, **kw) -> httpx.Response | None:
    """GET з автопаузою на 403/429 і 3 спробами."""
    host = httpx.URL(url).host
    if blocked_until.get(host,0) > asyncio.get_running_loop().time():
        raise SearchUnavailable(f'{host}: доступ обмежено; зупиняємо звернення на 15 хв; повторіть пізніше')
    for attempt in range(3):
        try:
            r = await client.get(url, headers=_headers(), timeout=25, follow_redirects=True, **kw)
            if r.status_code in (403, 429):
                blocked_until[host] = asyncio.get_running_loop().time() + 900
                pause = 15 * (attempt + 1) + random.uniform(0, 5)
                await bus.emit({"type": "log", "level": "warn",
                                "msg": f"OLX {r.status_code} — антибан-пауза {pause:.0f} с"})
                await asyncio.sleep(pause)
                raise SearchUnavailable(f'{host}: HTTP {r.status_code}. Не обходимо захист автоматично.')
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
            "region": ((o.get("location") or {}).get("region") or {}).get("name", ""),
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
    q = query.replace(" ", "-")
    url = (f"https://www.olx.ua/uk/list/q-{q}/?search%5Bfilter_float_price%3Afrom%5D={int(price_min or 0)}"
           f"&search%5Bfilter_float_price%3Ato%5D={int(price_max or 0)}&page={offset // limit + 1}")
    # Optional real browser rendering. No CAPTCHA bypass or stealth evasion.
    if await get_setting("scan_browser", False):
        try:
            from playwright.async_api import async_playwright
            async with async_playwright() as pw:
                browser = await pw.chromium.launch(headless=True)
                try:
                    page = await browser.new_page(viewport={"width":1366,"height":900}, locale="uk-UA")
                    await page.goto(url, wait_until="domcontentloaded", timeout=30000)
                    html = await page.content()
                finally:
                    await browser.close()
            r = httpx.Response(200, text=html, request=httpx.Request("GET",url))
        except ImportError:
            await bus.emit({"type":"log","level":"warn","msg":"Playwright не встановлено; використано HTML-режим"})
        except Exception as exc:
            await bus.emit({"type":"log","level":"warn","msg":f"Браузерний режим: {type(exc).__name__}"})
    # HTML fallback
    if r is None:
        r = await _get(client, url)
    if r is None:
        raise SearchUnavailable("OLX: сторінка пошуку недоступна")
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
    if not raw.get("url") or raw["url"].rstrip("/").endswith(".html") and "demo" in raw["url"]:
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


# ---------------- Store prices: explicit opt-in, conservative matching ----------------
async def get_store_price(model: str, category: str) -> float:
    key = model.lower().strip()
    if not key: return 0
    async with SessionLocal() as s:
        row = (await s.execute(select(StorePrice).where(StorePrice.model_key == key))).scalar_one_or_none()
        cached = (row.price, row.source, row.updated_at) if row else None
    if cached and cached[2] and datetime.now() - cached[2] < timedelta(hours=24):
        return cached[0]
    if cached and cached[1].startswith('manual'):
        return cached[0]  # A user's reference price is never overwritten by a web search.
    if not await get_setting('store_lookup_enabled', False):
        return cached[0] if cached else 0
    price, source = 0.0, 'hotline'
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await _get(client, 'https://hotline.ua/sr/', params={'q': model})
            if r:
                soup = BeautifulSoup(r.text, 'lxml')
                prices = []
                tokens = set(re.findall(r'[a-zа-яіїєґ0-9]+', key))
                for card in soup.select('.product-item, .catalog-item, [data-product-id]'):
                    title = card.get_text(' ',strip=True).lower()
                    if not tokens.issubset(set(re.findall(r'[a-zа-яіїєґ0-9]+',title))): continue
                    el = card.select_one('.price__value, [data-price]')
                    text = el.get('data-price','') if el else ''
                    text = text or (el.get_text() if el else '')
                    m = re.search(r'\d[\d\s]*',text)
                    if m:
                        value = float(re.sub(r'\s','',m.group()))
                        if 100 < value < 200000: prices.append(value)
                if prices: price = sorted(prices)[len(prices)//2]
    except (SearchUnavailable, Exception) as exc:
        await bus.emit({'type':'log','level':'warn','msg':f'Магазинні ціни: {type(exc).__name__}; використано кеш/довідник'})
    if not price and cached: return cached[0]
    if price:
        async with SessionLocal() as s:
            row = (await s.execute(select(StorePrice).where(StorePrice.model_key == key))).scalar_one_or_none()
            if row and not row.source.startswith('manual'):
                row.price, row.source, row.updated_at = price, source, datetime.now()
            elif not row:
                s.add(StorePrice(model_key=key,name=model,category=category,price=price,source=source))
            await s.commit()
    return price

# ---------------- Background scans ----------------
async def _emit_progress(kind: str, **kw):
    scan_state[kind].update(kw)
    await bus.emit({'type':'scan_progress','kind':kind,**scan_state[kind]})

def _register(kind):
    running_tasks[kind] = asyncio.current_task()

async def _finish(kind, stage='Завершено'):
    await _emit_progress(kind,running=False,stage=stage,finished_at=datetime.now(timezone.utc).isoformat())
    await bus.emit({'type':'scan_done','kind':kind})
    running_tasks.pop(kind,None)

def _check_cancel(kind):
    if cancel_events[kind].is_set(): raise asyncio.CancelledError

async def _collect(client, queries, price_min, price_max, delivery_only, min_listings, region='', kind='components'):
    collected, seen = [], set()
    async with SessionLocal() as s:
        excluded = set((await s.execute(select(BlacklistListing.olx_id))).scalars())
        excluded.update((await s.execute(select(Listing.olx_id).where(Listing.blacklisted == True))).scalars())
    exhausted = True
    for query in queries:
        offset = 0
        while offset < min_listings + 80:
            _check_cancel(kind)
            items = await olx_search(client,query + (' '+region if region else ''),price_min,price_max,delivery_only,offset)
            if not items: break
            fresh = 0
            for raw in items:
                if raw['olx_id'] in seen or raw['olx_id'] in excluded: continue
                if region and region.lower() not in (raw.get('city','')+' '+raw.get('region','')).lower(): continue
                if await _seller_blocked(raw.get('seller_name','')): continue
                seen.add(raw['olx_id']); fresh += 1
                if len(collected) < min_listings: collected.append(raw)
            await bus.emit({'type':'log','msg':f'«{query}» стор.{offset//40+1}: +{fresh}; зібрано {len(collected)}'})
            offset += 40
            if len(items) < 40: break
            if len(collected) >= min_listings:
                exhausted = False
                break
            await _sleep_profile('page')
        if len(collected) >= min_listings:
            exhausted = False
            break
    return collected, seen, exhausted

async def _seller_blocked(name):
    if not name: return False
    async with SessionLocal() as s:
        return bool((await s.execute(select(BlacklistSeller.id).where(BlacklistSeller.name == name))).first())

async def run_component_scan(categories, queries, price_min, price_max, delivery_only, min_listings, region=''):
    kind='components'
    if scan_state[kind]['running']: return
    _register(kind); cancel_events[kind].clear()
    await _emit_progress(kind,running=True,stage='Збір магазинів',processed=0,found=0,total=min_listings,
                         started_at=datetime.now(timezone.utc).isoformat(),finished_at=None)
    try:
        stopwords=await get_setting('stopwords',[]); gold=await get_setting('gold_threshold',9)
        query_list=list(queries)
        if not query_list:
            for category in categories or list(CATEGORY_QUERIES): query_list += CATEGORY_QUERIES.get(category,[category])
        for query in query_list[:8]:
            _check_cancel(kind)
            await get_store_price(normalize_model(query),'')
        await _emit_progress(kind,stage='Збір OLX')
        async with httpx.AsyncClient() as client:
            collected, _, _=await _collect(client,query_list,price_min,price_max,delivery_only,min_listings,region)
            groups={}
            for raw in collected:
                groups.setdefault(normalize_model(raw['title']).lower(),[]).append(raw)
            await _emit_progress(kind,stage='Детальний парсинг описів',total=len(collected))
            size=max(1,int(await get_setting('ai_batch_size',5)))
            for start in range(0,len(collected),size):
                _check_cancel(kind)
                batch=collected[start:start+size]
                for raw in batch:
                    _check_cancel(kind)
                    try:
                        await enrich_detail(client,raw)
                        if await _seller_blocked(raw.get('seller_name','')): raw['_skip']=True
                        await _sleep_profile('item')
                    except asyncio.CancelledError: raise
                    except SearchUnavailable: raise
                    except Exception as exc:
                        await bus.emit({'type':'log','level':'warn','msg':f'Опис недоступний: {type(exc).__name__}; аналіз неповних даних'})
                await _emit_progress(kind,stage='ШІ-аналіз' if await ai.configured() else 'Аналіз (евристика)')
                contexts=[]
                for raw in batch:
                    from statistics import median
                    peers=groups.get(normalize_model(raw['title']).lower(),[raw])
                    valid=[p for p in peers if not any(w in (p['title']+' '+p.get('description','')).lower() for w in stopwords)] or peers
                    valid=sorted(valid,key=lambda p:p['price'])
                    # Exclude upper price quintile; best five means best-ranked peers, not cheapest five.
                    clean=valid[:max(1,int(len(valid)*.8))]
                    med=median(p['price'] for p in clean)
                    top=sorted(clean,key=lambda p:heuristic_analyze(p,{'median':med},stopwords)['score'],reverse=True)[:5]
                    contexts.append({'median':med,'top_avg':sum(p['price'] for p in top)/len(top),
                                     'store_price':await get_store_price(normalize_model(raw['title']),detect_category(raw['title']))})
                analyses=await ai.analyze_batch(batch,contexts,stopwords)
                for raw,analysis in zip(batch,analyses):
                    _check_cancel(kind)
                    try:
                        if not raw.get('_skip'):
                            await _save_listing(raw,analysis)
                            scan_state[kind]['found']+=1
                            if analysis['score']>=gold:
                                await bus.emit({'type':'alert','level':'gold','msg':f'🏆 {analysis["score"]}/10: {raw["title"][:70]}',
                                                'listing_id':raw['olx_id'],'score':analysis['score']})
                                await alert_gold({**raw,**analysis})
                    except asyncio.CancelledError: raise
                    except Exception as exc:
                        await bus.emit({'type':'log','level':'error','msg':f'Лот пропущено: {type(exc).__name__}'})
                    scan_state[kind]['processed']+=1
                    await _emit_progress(kind)
        await bus.emit({'type':'log','level':'ok','msg':f'Скан завершено: збережено {scan_state[kind]["found"]} лотів'})
    except asyncio.CancelledError:
        await _finish(kind,'Зупинено · збережене залишилось'); return
    except SearchUnavailable as exc:
        await bus.emit({'type':'log','level':'warn','msg':str(exc)})
        await _finish(kind,'Недоступний OLX'); return
    except Exception as exc:
        await bus.emit({'type':'log','level':'error','msg':f'Помилка скану: {type(exc).__name__}'})
    finally:
        if scan_state[kind]['running']: await _finish(kind)

async def _save_listing(raw,a):
    async with SessionLocal() as s:
        row=(await s.execute(select(Listing).where(Listing.olx_id==raw['olx_id']))).scalar_one_or_none()
        if row is None: row=Listing(olx_id=raw['olx_id']); s.add(row)
        posted=raw.get('posted_at')
        if isinstance(posted,str):
            try: posted=datetime.fromisoformat(posted.replace('Z','+00:00')).replace(tzinfo=None)
            except ValueError: posted=None
        if not isinstance(posted,datetime): posted=row.posted_at or datetime.now()
        for key in ('url','title','description','price','photo','city','seller_name'):
            setattr(row,key,raw.get(key,''))
        row.posted_at=posted
        row.seller_since=str(raw.get('seller_since','')); row.seller_listings=int(raw.get('seller_listings') or 0)
        row.seller_rating=float(raw.get('seller_rating') or 0); row.has_delivery=bool(raw.get('has_delivery'))
        mapping={'category':'detected_category'}
        for key in ('normalized_model','is_bundle','bundle_items','bundle_separate_value','condition_analysis','red_flags',
                    'green_flags','analysis_mode','score','score_breakdown','ai_summary','target_bargain_price','market_median','market_top_avg','store_price','discount_pct'):
            setattr(row,mapping.get(key,key),a[key])
        row.source=raw.get('source','olx')
        await s.commit()

def stop_scan(kind): cancel_events[kind].set()

# ---------------- Market snapshots ----------------
async def run_market_scan(min_listings,price_min,price_max):
    kind='market'
    if scan_state[kind]['running']: return
    _register(kind); cancel_events[kind].clear(); now=datetime.now()
    await _emit_progress(kind,running=True,stage='Збір OLX (готові ПК)',processed=0,found=0,total=min_listings,
                         started_at=datetime.now(timezone.utc).isoformat(),finished_at=None)
    queries=['ігровий пк','игровой пк',"комп'ютер ігровий",'пк геймерський']
    complete=False; seen=set()
    try:
        async with SessionLocal() as s:
            previous=(await s.execute(select(MarketSnapshot).order_by(MarketSnapshot.id.desc()).limit(1))).scalar_one_or_none()
            same_range=bool(previous and previous.price_min==price_min and previous.price_max==price_max)
        async with httpx.AsyncClient() as client:
            collected,seen,exhausted=await _collect(client,queries,price_min,price_max,False,min_listings,kind='market')
            # A capped result is not proof that every previously tracked ad disappeared.
            complete=exhausted and len(collected)>=min_listings
            if not same_range: complete=False
            await _emit_progress(kind,stage='ШІ-екстракція конфігурацій',total=len(collected))
            for start in range(0,len(collected),5):
                batch=collected[start:start+5]
                for raw in batch:
                    _check_cancel(kind)
                    await enrich_detail(client,raw); await _sleep_profile('item')
                configs=await ai.extract_pc_batch(batch)
                for raw,cfg in zip(batch,configs):
                    _check_cancel(kind)
                    await _touch_pc(raw,now,cfg)
                    scan_state[kind]['processed']+=1
                    await _emit_progress(kind)
            async with SessionLocal() as s:
                s.add(MarketSnapshot(complete=complete,count=len(seen),price_min=price_min,price_max=price_max))
                await s.commit()
        await refresh_market_statuses(seen if complete else None,now)
        await bus.emit({'type':'log','level':'ok','msg':f'Зліпок: {len(seen)} ПК; повне покриття: {"так" if complete else "ні — продажі не доводимо"}'})
    except asyncio.CancelledError:
        await _finish(kind,'Зупинено · неповний зліпок'); return
    except SearchUnavailable as exc:
        await bus.emit({'type':'log','level':'warn','msg':str(exc)})
        await _finish(kind,'Недоступний OLX'); return
    except Exception as exc:
        await bus.emit({'type':'log','level':'error','msg':f'Помилка ринку: {type(exc).__name__}'})
    finally:
        if scan_state[kind]['running']: await _finish(kind)

async def _touch_pc(raw,now,cfg):
    async with SessionLocal() as s:
        row=(await s.execute(select(PcListing).where(PcListing.olx_id==raw['olx_id']))).scalar_one_or_none()
        if row is None:
            posted=raw.get('posted_at')
            if isinstance(posted,str):
                try: posted=datetime.fromisoformat(posted.replace('Z','+00:00')).replace(tzinfo=None)
                except ValueError: posted=None
            first=posted if isinstance(posted,datetime) and posted<now else now
            row=PcListing(olx_id=raw['olx_id'],first_seen=first,price_history=[])
            s.add(row); scan_state['market']['found']+=1
        elif row.status in ('sold_fast','sold_slow','stale'):
            row.relisted=True
        row.last_seen=now; row.last_snapshot=now; row.missed_count=0
        row.status='price_dropped' if row.price_drops else 'active'
        for key in ('url','title','description','price','photo','city'): setattr(row,key,raw.get(key,''))
        for key in ('gpu','cpu','platform','ram','ssd','rgb_case'): setattr(row,key,cfg.get(key,'' if key!='rgb_case' else False))
        history=list(row.price_history or [])
        if not history or abs(history[-1]['price']-row.price)>1:
            if history and row.price<history[-1]['price']: row.price_drops+=1
            history.append({'date':now.isoformat(),'price':row.price}); row.price_history=history
        row.source='olx'
        await s.commit()

async def refresh_market_statuses(seen_now,now=None):
    now=now or datetime.now()
    async with SessionLocal() as s:
        rows=(await s.execute(select(PcListing).where(PcListing.source!='demo'))).scalars().all()
        for row in rows:
            age=max(0,(now-row.first_seen).total_seconds()/86400)
            row.days_on_market=round(age,1)
            if seen_now is not None:
                if row.olx_id in seen_now:
                    row.missed_count=0
                    row.status='stale' if age>=15 or row.price_drops>=2 else ('price_dropped' if row.price_drops else 'active')
                elif row.last_snapshot and (now-row.last_snapshot).total_seconds()>=86400 and not row.relisted:
                    row.missed_count+=1; row.last_snapshot=now
                    # Two complete observations at least 24h apart reduce false positives.
                    if row.missed_count>=2:
                        if 1<=age<=7 and row.price_drops==0:
                            row.status,row.days_to_sell='sold_fast',round(age,1)
                        elif age>=15 or row.price_drops>=2: row.status='stale'
                        else: row.status,row.days_to_sell='sold_slow',round(age,1)
            elif row.status in ('active','price_dropped') and (age>=15 or row.price_drops>=2): row.status='stale'
        await s.commit()
