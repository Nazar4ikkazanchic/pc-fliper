"""Конструктор ПК: сумісність, автопідбір, фінансова модель, оцінка збірки."""
import re
from datetime import datetime

from sqlalchemy import select

from .db import SessionLocal, get_setting
from .models import Listing, PcListing, StorePrice
from .ai import clamp, liquidity, ref_price, detect_category

SLOTS = ["CPU", "GPU", "Материнська плата", "RAM", "SSD", "Блок живлення", "Корпус", "Охолодження"]


def bundle_slot(name):
    if re.search(r'ryzen|xeon|core i|i[3579][- ]?\d',name,re.I): return 'CPU'
    if re.search(r'\b(rx|gtx|rtx|gt)\s?\d',name,re.I): return 'GPU'
    if re.search(r'ddr[345]|\b\d+\s?gb\b',name,re.I): return 'RAM'
    if re.search(r'\b[abhxz]\d{2,3}m?\b',name,re.I): return 'Материнська плата'
    return detect_category(name)

def flatten_parts(parts):
    flat=[]
    for part in parts:
        if part.get('slot')!='Комплект': flat.append(dict(part)); continue
        charged=False
        for item in part.get('bundle_items') or [part['name']]:
            flat.append({**part,'slot':bundle_slot(item),'name':item,'price':0 if charged else part['price']})
            charged=True
    return flat

def cpu_socket(name):
    n=name.lower()
    m=re.search(r'ryzen\s?[3579]\s?(\d{4})',n)
    if m:
        generation=int(m.group(1)[0])
        return 'AM5' if generation>=7 else 'AM4'
    m=re.search(r'i[3579][-\s]?(\d{4,5})',n)
    if m:
        digits=int(m.group(1)[:2]) if len(m.group(1))==5 else int(m.group(1)[0])
        return {2:'LGA1155',3:'LGA1155',4:'LGA1150',6:'LGA1151',7:'LGA1151',8:'LGA1151v2',9:'LGA1151v2',
                10:'LGA1200',11:'LGA1200',12:'LGA1700',13:'LGA1700',14:'LGA1700'}.get(digits,'?')
    if 'xeon' in n:
        if re.search(r'v[34]\b',n): return 'LGA2011-3'
        if re.search(r'e5.*v[12]\b',n): return 'LGA2011'
    return '?'

def mb_socket(name):
    m=re.search(r'\b([abhxz]\d{2,3})m?\b',name.lower())
    if not m: return '?'
    chip=m.group(1)
    for sockets,chips in [('AM4','a320 b350 x370 b450 x470 a520 b550 x570'),
                          ('AM5','a620 b650 x670 b850 x870'),('LGA2011-3','x99'),('LGA2011','x79'),
                          ('LGA1155','h61 b75 z77 h77'),('LGA1150','h81 b85 z97 h97'),
                          ('LGA1151','h110 b150 b250 z170 z270 h170'),('LGA1151v2','h310 b360 z370 z390 h370'),
                          ('LGA1200','h410 b460 h470 z490 h510 b560 h570 z590'),
                          ('LGA1700','h610 b660 z690 b760 z790'),('LGA1851','b860 z890')]:
        if chip in chips.split(): return sockets
    return '?'

SOCKET_RAM = {
    "AM4": "DDR4", "AM5": "DDR5", "LGA1155": "DDR3", "LGA1150": "DDR3",
    "LGA1151": "DDR4", "LGA1151v2": "DDR4", "LGA1200": "DDR4",
    "LGA1700": "DDR4/DDR5", "LGA1851": "DDR5", "LGA2011": "DDR3", "LGA2011-3": "DDR4",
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


def check_compatibility(raw_parts: list) -> list[dict]:
    parts=flatten_parts(raw_parts)
    issues = []

    def add(level, msg):
        issues.append({"level": level, "msg": msg})

    seen_slots=set()
    for p in parts:
        if p.get('slot') in seen_slots: issues.append({'level':'error','msg':f'Двічі додано слот {p.get("slot")}; перевірте склад комплекту'})
        seen_slots.add(p.get('slot'))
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
            if expected_ram == 'DDR4/DDR5':
                add('warn', 'LGA1700: конкретна плата підтримує або DDR4, або DDR5 — перевірте її специфікацію')
            elif rt not in expected_ram:
                add("error", f"RAM {rt} не підходить до платформи ({expected_ram})")
            else:
                add("ok", f"Тип пам'яті OK: {rt}")
    if ram and not expected_ram:
        add('warn', 'Тип RAM не перевірено: додайте плату або відомий CPU')
    if cpu and mb and cs==ms and re.search(r'ryzen [3579] 5',cpu['name'],re.I) and re.search(r'a320|b350|x370|b450|x470',mb['name'],re.I):
        add('warn','Ryzen 5000 на старій платі: перевірте підтримку CPU та версію BIOS')
    if get_part(parts,'Корпус') and mb:
        case=get_part(parts,'Корпус')['name'].lower(); board=mb['name'].lower()
        if re.search(r'\bitx\b',case) and not re.search(r'\b(?:[abhxz]\d{2,3}i)\b',board):
            add('error','Mini-ITX корпус потребує Mini-ITX плату')
        elif 'matx' in case or 'micro-atx' in case:
            if re.search(r'\batx\b',board) and not re.search(r'matx|micro|\b[abhxz]\d{2,3}m\b',board):
                add('error','ATX плата не вміщується в mATX корпус')
    if gpu and psu and re.search(r'rtx (?:3070|3080|3090)|rx 6900',gpu['name'],re.I):
        add('warn','Потужна GPU: перевірте PCIe-розʼєми та вимоги виробника до БЖ')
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
        sold = (await s.execute(select(PcListing).where(PcListing.status.in_(["sold_fast", "sold_slow"]), PcListing.source != "demo"))).scalars().all()
    def model_tokens(name):
        return {t.replace(' ','') for t in re.findall(r'(?:rx|gtx|rtx|ryzen|xeon|i[3579])[- ]?\d{3,5}(?:\s?(?:xt|super|ti|f))?',name.lower())}
    gt,ct=model_tokens(gpu_name),model_tokens(cpu_name)
    matches=[pc for pc in sold if gt and gt & model_tokens(pc.gpu) and (not ct or ct & model_tokens(pc.cpu))]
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
    commission = round(sale * float(await get_setting('sale_commission_pct',0)) / 100 +
                       float(await get_setting('sale_commission_fixed',0))) if sale else 0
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


async def auto_build(budget):
    from itertools import product
    async with SessionLocal() as s:
        rows=(await s.execute(select(Listing).where(Listing.blacklisted==False,Listing.score>=5,
                                                    Listing.source!='demo').order_by(Listing.score.desc()))).scalars().all()
        store=(await s.execute(select(StorePrice).where(StorePrice.price>0))).scalars().all()
    promo=float(await get_setting('promo_budget',0))
    if not rows: return {'parts':[],'error':'Немає реальних лотів. Запустіть скан; демо-лоти не використовуються для автозакупівлі.'}
    def lot_part(l,slot):
        return {'slot':slot,'name':l.normalized_model or l.title,'price':l.price,'seller':l.seller_name or f'Продавець {l.olx_id}',
                'is_new':False,'listing_id':l.id,'url':l.url,'score':l.score,'bundle_items':l.bundle_items}
    pools={slot:[lot_part(l,slot) for l in rows if not l.is_bundle and l.category==cat][:5]
           for slot,cat in [('CPU','CPU'),('GPU','GPU'),('Материнська плата','Материнські плати'),('RAM','RAM')]}
    bases=[flatten_parts([lot_part(l,'Комплект')])[:4] for l in rows if l.is_bundle][:6]
    if all(pools[k] for k in ('CPU','GPU','Материнська плата','RAM')):
        bases.extend(list(combo) for combo in product(pools['CPU'],pools['Материнська плата'],pools['RAM'],pools['GPU']))
    extras=[]
    for slot,cat in [('SSD','SSD'),('Блок живлення','Блоки живлення'),('Корпус','Корпуси')]:
        items=sorted([r for r in store if r.category==cat],key=lambda r:r.price)
        if not items: return {'parts':[],'error':f'Додайте ціну нового товару «{cat}» у Налаштування → Довідник цін'}
        r=items[0]
        extras.append({'slot':slot,'name':r.name,'price':r.price,'seller':'Магазин','is_new':True})
    best=None
    for base in bases:
        parts=base+extras
        if len({p['slot'] for p in parts})!=len(parts): continue
        fin=await compute_financials(parts,promo)
        if fin['total_cost']+fin['commission']>budget or any(i['level']=='error' for i in fin['compatibility']): continue
        key=(fin['net_profit'],fin['score'],-fin['sale_days_est'])
        if best is None or key>best[0]: best=(key,{'parts':parts,'flat_parts':parts,'budget':budget,'spent':fin['parts_sum'],**fin})
    return best[1] if best else {'parts':[],'error':'Немає сумісної повної конфігурації в цьому бюджеті з урахуванням доставки, розхідників і комісії'}
