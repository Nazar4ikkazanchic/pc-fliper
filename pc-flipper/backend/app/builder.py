"""Конструктор ПК: сумісність, автопідбір, фінансова модель, оцінка збірки."""
import re
from datetime import datetime

from sqlalchemy import select

from .db import SessionLocal, get_setting
from .models import Listing, PcListing, StorePrice
from .ai import clamp, liquidity, ref_price

SLOTS = ["CPU", "GPU", "Материнська плата", "RAM", "SSD", "Блок живлення", "Корпус", "Охолодження"]


def cpu_socket(name: str) -> str:
    n = name.lower()
    if re.search(r"ryzen\s?[3579]\s?[1-5]\d{3}", n):
        return "AM4"
    if re.search(r"ryzen\s?[3579]\s?[79]\d{3}", n):
        return "AM5"
    m = re.search(r"i[3579][-\s]?(\d{4,5})", n)
    if m:
        gen = m.group(1)
        digits = int(gen[:2]) if len(gen) == 5 else int(gen[0])
        return {1: "?", 2: "LGA1155", 3: "LGA1155", 4: "LGA1150", 6: "LGA1151", 7: "LGA1151",
                8: "LGA1151v2", 9: "LGA1151v2", 10: "LGA1200", 11: "LGA1200",
                12: "LGA1700", 13: "LGA1700", 14: "LGA1700"}.get(digits, "?")
    if "xeon" in n:
        if re.search(r"v[34]", n):
            return "LGA2011-3"
        return "LGA2011"
    return "?"


def mb_socket(name: str) -> str:
    n = name.lower()
    m = re.search(r"\b([abhxz])(\d{2,3})m?\b", n)
    if not m:
        return "?"
    chip = m.group(1) + m.group(2)
    if chip in ("a320", "b350", "x370", "b450", "x470", "a520", "b550", "x570"):
        return "AM4"
    if chip in ("a620", "b650", "x670"):
        return "AM5"
    if chip in ("x99",):
        return "LGA2011-3"
    if chip in ("x79",):
        return "LGA2011"
    if chip in ("h61", "b75", "z77", "h77"):
        return "LGA1155"
    if chip in ("h81", "b85", "z97", "h97"):
        return "LGA1150"
    if chip in ("h110", "b150", "b250", "z170", "z270", "h170"):
        return "LGA1151"
    if chip in ("h310", "b360", "z370", "z390", "h370"):
        return "LGA1151v2"
    if chip in ("h410", "b460", "h470", "z490", "h510", "b560", "h570", "z590"):
        return "LGA1200"
    if chip in ("h610", "b660", "z690", "b760", "z790"):
        return "LGA1700"
    return "?"


SOCKET_RAM = {
    "AM4": "DDR4", "AM5": "DDR5", "LGA1155": "DDR3", "LGA1150": "DDR3",
    "LGA1151": "DDR4", "LGA1151v2": "DDR4", "LGA1200": "DDR4",
    "LGA1700": "DDR4/DDR5", "LGA2011": "DDR3", "LGA2011-3": "DDR4",
}

GPU_TDP = {"rx 580": 185, "rx 570": 150, "rx 550": 50, "rx 5700": 225, "rx 6600": 132,
           "gtx 1050": 75, "gtx 1060": 120, "gtx 1070": 150, "gtx 1080": 180,
           "gtx 1650": 75, "gtx 1660": 125, "rtx 2060": 160, "rtx 3060": 170, "rtx 3070": 220}
GPU_TIER = {"gt 1030": 1, "rx 550": 1, "gtx 1050": 2, "rx 570": 3, "rx 580": 3, "gtx 1060": 3,
            "gtx 1070": 4, "gtx 1660": 4, "gtx 1080": 5, "rx 5700": 5, "rtx 2060": 5,
            "rx 6600": 6, "rtx 3060": 6, "rtx 3070": 7}
CPU_TIER = {"xeon": 2, "ryzen 5 1600": 3, "ryzen 5 2600": 3, "ryzen 7 2700": 4, "ryzen 5 3600": 4,
            "i3-10100": 3, "i5-10400": 4, "i7-8700": 4, "ryzen 5 5600": 5, "i5-12400": 5}


def _match_table(name: str, table: dict, default=0):
    n = name.lower()
    best, val = 0, default
    for k, v in table.items():
        if k in n and len(k) > best:
            best, val = len(k), v
    return val


def get_part(parts: list, slot: str) -> dict | None:
    for p in parts:
        if p.get("slot") == slot:
            return p
    return None


def check_compatibility(parts: list) -> list[dict]:
    issues = []

    def add(level, msg):
        issues.append({"level": level, "msg": msg})

    cpu, mb, ram, psu, gpu = (get_part(parts, s) for s in ("CPU", "Материнська плата", "RAM", "Блок живлення", "GPU"))
    cs = cpu_socket(cpu["name"]) if cpu else "?"
    ms = mb_socket(mb["name"]) if mb else "?"
    if cpu and mb:
        if cs != "?" and ms != "?" and cs != ms:
            add("error", f"Несумісний сокет: CPU {cs} ≠ плата {ms}")
        elif cs == "?" or ms == "?":
            add("warn", "Не вдалося визначити сокет — перевір вручну")
        else:
            add("ok", f"Сокет OK: {cs}")
    expected_ram = SOCKET_RAM.get(ms if ms != "?" else cs, "")
    if ram and expected_ram:
        rt = re.search(r"ddr[345]", ram["name"], re.I)
        if rt:
            rt = rt.group(0).upper()
            if rt not in expected_ram:
                add("error", f"RAM {rt} не підходить до платформи ({expected_ram})")
            else:
                add("ok", f"Тип пам'яті OK: {rt}")
    tdp_cpu = 95 if cpu and "xeon" in cpu["name"].lower() else 65
    tdp_gpu = _match_table(gpu["name"], GPU_TDP, 150) if gpu else 0
    need = round((tdp_cpu + tdp_gpu + 100) * 1.3)
    if psu:
        m = re.search(r"(\d{3,4})\s?(w|вт)", psu["name"], re.I)
        watt = int(m.group(1)) if m else 0
        if watt and watt < need:
            add("error", f"БЖ {watt}W замалий — потрібно ≥{need}W")
        elif watt:
            add("ok", f"БЖ {watt}W достатньо (рекомендовано ≥{need}W)")
        else:
            add("warn", f"Невідома потужність БЖ, потрібно ≥{need}W")
        if not psu.get("is_new"):
            add("warn", "Б/в блок живлення — ризик для всієї збірки, краще новий")
    elif gpu:
        add("warn", f"Немає БЖ у збірці (потрібно ≥{need}W)")
    if cpu and gpu:
        ct, gt = _match_table(cpu["name"], CPU_TIER, 3), _match_table(gpu["name"], GPU_TIER, 3)
        if gt - ct >= 3:
            add("warn", f"Bottleneck: слабкий CPU для цієї GPU (рівень {ct} vs {gt})")
        elif ct - gt >= 3:
            add("warn", "Сильний CPU зі слабкою GPU — для ігор переплата за процесор")
    for slot in SLOTS:
        if slot != "Охолодження" and not get_part(parts, slot):
            add("warn", f"Порожній слот: {slot}")
    return issues


async def estimate_sale(parts: list) -> tuple[float, float, str]:
    """Прогноз ціни/часу продажу: дані ринку ПК -> евристика."""
    gpu, cpu = get_part(parts, "GPU"), get_part(parts, "CPU")
    gpu_name = (gpu or {}).get("name", "").lower()
    cpu_name = (cpu or {}).get("name", "").lower()
    parts_sum = sum(float(p.get("price") or 0) for p in parts)
    async with SessionLocal() as s:
        sold = (await s.execute(select(PcListing).where(PcListing.status.in_(["sold_fast", "sold_slow"])))).scalars().all()
    matches = []
    for pc in sold:
        g, c = pc.gpu.lower(), pc.cpu.lower()
        g_hit = gpu_name and g and (g.split()[0] in gpu_name or gpu_name.split()[0] in g) and any(
            tok in gpu_name and tok in g for tok in re.findall(r"\d{3,4}", gpu_name))
        c_hit = cpu_name and c and any(tok in cpu_name and tok in c for tok in re.findall(r"\d{4}", cpu_name))
        if g_hit and (c_hit or not cpu_name):
            matches.append(pc)
    rgb = any("скло" in p.get("name", "").lower() or "rgb" in p.get("name", "").lower()
              for p in parts if p.get("slot") == "Корпус")
    if matches:
        avg_price = sum(p.price for p in matches) / len(matches)
        avg_days = sum(p.days_to_sell or 3 for p in matches) / len(matches)
        sale = round((avg_price * 0.6 + parts_sum * 1.25 * 0.4) / 50) * 50
        if rgb:
            sale += 300
        return sale, round(avg_days, 1), f"ринок ({len(matches)} схожих продажів)"
    sale = round(parts_sum * (1.3 if rgb else 1.24) / 50) * 50
    liq = max(liquidity(gpu_name), liquidity(cpu_name))
    days = round(clamp(14 - liq * 6, 3, 14), 1)
    return sale, days, "евристика (немає даних ринку)"


async def compute_financials(parts: list, promo: float = 0, sale_override: float = 0) -> dict:
    delivery_unit = await get_setting("delivery_cost", 110)
    consumables = await get_setting("consumables_cost", 150)
    parts_sum = sum(float(p.get("price") or 0) for p in parts)
    sellers = {p.get("seller") for p in parts if p.get("seller") and not p.get("is_new")}
    delivery = len(sellers) * delivery_unit
    sale, days, basis = await estimate_sale(parts)
    if sale_override:
        sale = sale_override
    commission = round(sale * 0.02 + 20) if sale else 0
    cost = parts_sum + delivery + consumables + promo
    net = sale - commission - cost
    roi = round(net / cost * 100, 1) if cost else 0
    issues = check_compatibility(parts)
    errors = sum(1 for i in issues if i["level"] == "error")
    warns = sum(1 for i in issues if i["level"] == "warn")
    liq = max([liquidity(p.get("name", "")) for p in parts] or [0.8])
    score = clamp(4.0 + roi / 12 + liq * 1.6 - errors * 2.5 - warns * 0.35 - max(0, days - 7) * 0.15, 0, 10)
    return {
        "parts_sum": round(parts_sum), "unique_sellers": len(sellers), "delivery": delivery,
        "consumables": consumables, "promo": promo, "commission": commission, "total_cost": round(cost),
        "sale_price_est": sale, "sale_days_est": days, "sale_basis": basis,
        "net_profit": round(net), "roi": roi, "score": round(score, 1), "compatibility": issues,
    }


async def auto_build(budget: float) -> dict:
    """Жадібний підбір найкращих лотів під бюджет + нові розхідники з довідника."""
    async with SessionLocal() as s:
        rows = (await s.execute(
            select(Listing).where(Listing.blacklisted == False, Listing.score >= 5)  # noqa: E712
            .order_by(Listing.score.desc()))).scalars().all()
        store = (await s.execute(select(StorePrice))).scalars().all()
    store_map: dict[str, StorePrice] = {}
    for r in store:  # найдешевша позиція в категорії
        if r.category and (r.category not in store_map or r.price < store_map[r.category].price):
            store_map[r.category] = r

    def store_part(slot: str, fallback_name: str, fallback_price: float) -> dict:
        r = store_map.get(slot)
        return {"slot": slot, "name": r.name if r else fallback_name,
                "price": r.price if r else fallback_price, "seller": "Магазин", "is_new": True,
                "listing_id": None, "url": ""}

    def lot_part(l: Listing, slot: str) -> dict:
        return {"slot": slot, "name": l.normalized_model or l.title, "price": l.price,
                "seller": l.seller_name or f"Продавець {l.olx_id}", "is_new": False,
                "listing_id": l.id, "url": l.url, "score": l.score}

    best_result = None
    bundles = [l for l in rows if l.is_bundle]
    candidates = [None] + bundles[:4]
    for bundle in candidates:
        parts: list[dict] = []
        spent = 0.0
        if bundle:
            parts.append({"slot": "Комплект", "name": bundle.normalized_model or bundle.title,
                          "price": bundle.price, "seller": bundle.seller_name or "Продавець",
                          "is_new": False, "listing_id": bundle.id, "url": bundle.url,
                          "bundle_items": bundle.bundle_items, "score": bundle.score})
            spent += bundle.price
            covered = set()
            for it in bundle.bundle_items or []:
                if re.search(r"ryzen|xeon|i[3579]", it, re.I):
                    covered.add("CPU")
                elif re.search(r"rx|gtx|rtx", it, re.I):
                    covered.add("GPU")
                elif re.search(r"ddr|\d+\s?gb", it, re.I):
                    covered.add("RAM")
                else:
                    covered.add("Материнська плата")
            if not covered:
                covered = {"CPU", "Материнська плата", "RAM"}
        else:
            covered = set()
        # добираємо незакриті слоти CPU / плата / RAM з бази
        for slot in ("CPU", "Материнська плата", "RAM"):
            if slot in covered:
                continue
            cat = {"CPU": "CPU", "Материнська плата": "Материнські плати", "RAM": "RAM"}[slot]
            pool = [l for l in rows if l.category == cat and not l.is_bundle]
            pick = next((l for l in pool if spent + l.price < budget * 0.55), None)
            if pick:
                parts.append(lot_part(pick, slot))
                spent += pick.price
                covered.add(slot)
        # GPU — найдорожча ліквідна в залишку бюджету (якщо ще не закрита комплектом)
        if "GPU" not in covered:
            gpu_pool = [l for l in rows if l.category == GPU_CAT and not l.is_bundle]
            reserve = 2600  # нові SSD+БЖ+корпус+кулер
            gpu_pick = next((l for l in gpu_pool if spent + l.price <= budget - reserve), None)
            if gpu_pick:
                parts.append(lot_part(gpu_pick, "GPU"))
                spent += gpu_pick.price
        for slot, name, price in (("SSD", "SSD 512GB NVMe (новий)", 1150),
                                  ("Блок живлення", "БЖ 600W 80+ Bronze (новий)", 1600),
                                  ("Корпус", "Корпус mATX скло + 3 RGB (новий)", 1300),
                                  ("Охолодження", "Кулер башня 4 теплотрубки (новий)", 550)):
            sp = store_part(slot, name, price)
            if spent + sp["price"] <= budget * 1.05:
                parts.append(sp)
                spent += sp["price"]
        # розгортаємо комплект для перевірки сумісності:
        # ціна комплекту зараховується один раз (на перший елемент)
        flat = []
        for p in parts:
            if p["slot"] == "Комплект":
                items = p.get("bundle_items") or [p["name"]]
                for idx, item in enumerate(items):
                    slot = ("CPU" if re.search(r"ryzen|xeon|i[3579]", item, re.I) else
                            "GPU" if re.search(r"rx|gtx|rtx", item, re.I) else
                            "RAM" if re.search(r"ddr|\d+\s?gb", item, re.I) else "Материнська плата")
                    flat.append({**p, "slot": slot, "name": item,
                                 "price": p["price"] if idx == 0 else 0})
            else:
                flat.append(p)
        fin = await compute_financials(flat, promo=0)
        result = {"parts": parts, "flat_parts": flat, "budget": budget, "spent": round(spent), **fin}
        errors = sum(1 for i in fin["compatibility"] if i["level"] == "error")
        key = (errors == 0, fin["net_profit"], fin["score"])
        if best_result is None or key > best_result[0]:
            best_result = (key, result)
    return best_result[1] if best_result else {"parts": [], "error": "Немає лотів у базі — запусти скан або демо-дані"}


GPU_CAT = "GPU"
