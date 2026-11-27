"""Демо-дані: реалістичні лоти, ринок готових ПК, довідник цін, збірки."""
import random
from datetime import datetime, timedelta

from sqlalchemy import select, func, delete

from .db import SessionLocal
from .models import Listing, PcListing, StorePrice, Build
from .ai import heuristic_analyze
from .events import bus

CITIES = ["Київ", "Львів", "Одеса", "Харків", "Дніпро", "Вінниця", "Запоріжжя", "Івано-Франківськ"]
SELLERS = [
    ("Олександр", "2019", 8, 4.9, True), ("Ігор", "2021", 14, 4.7, True),
    ("TechShop UA", "2020", 132, 4.6, True), ("Марія", "2022", 5, 5.0, True),
    ("Андрій", "2018", 22, 4.8, True), ("Володимир", "2023", 9, 4.5, False),
    ("PC Trade", "2021", 210, 4.4, True), ("Сергій", "2017", 11, 4.9, True),
    ("Дмитро", "2026", 2, 0, False), ("Наталія", "2020", 6, 4.9, True),
]

# (title, description, price, median, store, seller_idx, days_ago)
LOTS = [
    ("RX 580 8GB Sapphire Nitro+ повний комплект", "Домашнє використання, не майнінг. Є тести FurMark 20 хв, температури 68°. Оригінальна коробка, чек. Пломби на місці. Можливий невеликий торг. OLX Доставка.", 1950, 2600, 0, 0, 0),
    ("GTX 1660 Super Gaming X MSI", "Карта з домашнього ПК сина, обслугована, замінена термопаста. Тести AIDA64 і FurMark є, скину відео. Коробка є. Торг доречний.", 3900, 4800, 0, 4, 0),
    ("Комплект AM4: Ryzen 5 2600 + B450M + 16GB DDR4", "Продам комплект: процесор Ryzen 5 2600, материнська B450M DS3H, оперативна 16GB DDR4 3200. Все працює, тести є. Домашнє використання, не майнінг. OLX Доставка.", 3300, 4200, 0, 7, 0),
    ("RTX 2060 6GB Palit Dual", "Після апгрейду. Працює ідеально, температури в нормі. Є коробка. Невеликий торг.", 5100, 5800, 0, 1, 1),
    ("Ryzen 5 3600 BOX", "Процесор з домашнього ПК, працює відмінно._BOX повний, кулер у комплекті. Тести є.", 1850, 2200, 0, 0, 0),
    ("RX 570 8GB PowerColor Red Devil", "Не перевіряв, дісталась у спадок. Продаю як є, без повернень.", 1300, 2200, 0, 8, 1),
    ("GTX 1060 6GB ASUS Dual OC", "Домашня карта, не майнінг. FurMark пройшла, скрін є. Коробка, чек. OLX доставка є.", 2150, 2700, 0, 9, 0),
    ("Комплект X99: Xeon E5-2666 v3 + плата + 16GB DDR4", "Робочий комплект з сервера. Все працює, але без тестів. Торг.", 2400, 3000, 0, 5, 2),
    ("Материнська плата B450M DS3H", "Після апгрейду, повністю робоча. Пломби цілі, комплектний I/O shield. Є коробка.", 1250, 1600, 0, 4, 1),
    ("GTX 1070 8GB MSI Armor", "Працює, але були артефакти в іграх, зараз ніби нормально. На запчастини або під відновлення. Без повернень.", 1800, 3600, 0, 8, 3),
    ("Ryzen 5 5600 OEM", "Новий, не встановлювався, лишився після збірки. Чек є, гарантія магазину 12 міс.", 3050, 3300, 4300, 2, 0),
    ("16GB DDR4 3200 Kingston Fury (2x8)", "Домашнє використання, працює ідеально. XMP профілі є.", 850, 1100, 1400, 9, 1),
    ("SSD 480GB Kingston A400", "Стан 98% по CrystalDiskInfo, скрін є. Домашній ПК.", 550, 800, 1150, 1, 0),
    ("Блок живлення 600W Chieftec Proton 80+ Bronze", "Новий, запакований. Чек і гарантія. Продаю бо подарували.", 1250, 1600, 1750, 7, 1),
    ("Корпус mATX скло + 3 RGB вентилятори", "Новий корпус, розпакував але не підійшов. Скло, підсвітка, 3 вертушки.", 950, 1300, 1450, 4, 0),
    ("Кулер Deepcool GAMMAXX 400 V2", "Башня 4 теплотрубки, кріплення AM4/LGA1700. Стан ідеал.", 400, 550, 700, 1, 2),
    ("RTX 3060 12GB Gigabyte Eagle", "Карта після майнінгу 8 місяців, обслугована, температури ок. Тестів немає, не перевіряв детально.", 6500, 8500, 0, 6, 1),
    ("i5-10400F + H510M комплект", "Комплект процесор i5-10400F і материнська H510M. Все працює, домашній офісний ПК. Тести CPU-Z є.", 3100, 4000, 0, 0, 1),
    ("RX 6600 8GB Sapphire Pulse", "Домашнє використання, ідеальний стан. Коробка, чек, залишок гарантії. Торг мінімальний.", 5400, 6000, 7800, 4, 0),
    ("8GB DDR4 2666 Samsung", "Робоча планка з офісного ПК.", 380, 550, 700, 5, 2),
    ("SSD NVMe 512GB WD SN570", "Новий, запечатаний. Гарантія 3 роки, чек.", 900, 1100, 1350, 2, 0),
    ("Блок живлення 500W б/в Aerocool", "Знятий з робочого ПК. Не перевіряв під навантаженням.", 400, 900, 1400, 8, 4),
    ("GTX 1050 Ti 4GB", "Не включається ПК, можливо карта жива, продаю як є під ремонт. Донор.", 700, 1700, 0, 8, 2),
    ("Ryzen 7 2700 + кулер", "8 ядер, домашній ПК, не розганявся. Тести є, температури чудові.", 1600, 1900, 0, 7, 1),
    ("Материнська B550M Pro-VDH WiFi", "Стан нової, тиждень у використанні. Повний комплект, чек, гарантія.", 2100, 2400, 3100, 9, 0),
    ("Комплект: Ryzen 5 3600 + B450 + 16GB + RX 580", "Повний робочий комплект з ігрового ПК. Все тестувалось разом, FurMark+OCCT. Домашнє використання. Торг при швидкому викупі.", 5200, 6800, 0, 0, 0),
    ("Корпус ATX скло be quiet", "Стан гарний, повний комплект вентиляторів. Самовивіз або OLX Доставка.", 1100, 1500, 2200, 1, 3),
    ("SSD 1TB Crucial BX500", "Стан 95%, домашній ПК, скрін CrystalDiskInfo є.", 1300, 1700, 2100, 4, 1),
    ("i3-10100F BOX", "Процесор новий, коробка запечатана, чек.", 1350, 1500, 1900, 2, 0),
    ("A320M-K ASUS", "Робоча плата AM4, оновлений BIOS під Ryzen 5000. Пломби цілі.", 800, 1000, 0, 5, 2),
]


async def seed_demo(force: bool = False) -> dict:
    async with SessionLocal() as s:
        count = (await s.execute(select(func.count(Listing.id)))).scalar()
        if count and not force:
            return {"seeded": False, "msg": "База вже містить лоти"}
        for model in (Listing,PcListing,Build):
            await s.execute(delete(model).where(model.source=='demo'))
        now = datetime.now()
        added = 0
        for i, (title, desc, price, median, store, si, days) in enumerate(LOTS):
            name, since, nlist, rating, delivery = SELLERS[si]
            raw = {
                "olx_id": f"demo{i:03d}", "url": f"https://www.olx.ua/d/uk/obyavlenie/demo{i:03d}.html",
                "title": title, "description": desc, "price": price, "photo": "demo",
                "city": CITIES[i % len(CITIES)], "posted_at": (now - timedelta(days=days, hours=i % 12)).isoformat(),
                "seller_name": name, "seller_since": since, "seller_listings": nlist,
                "seller_rating": rating, "has_delivery": delivery, "source": "demo",
            }
            a = heuristic_analyze(raw, {"median": median, "top_avg": median * 1.1, "store_price": store},
                                  stopwords=["не перевіряв", "артефакти", "на запчастини", "під ремонт",
                                             "не включається", "без повернень", "донор", "відвал"])
            s.add(Listing(
                olx_id=raw["olx_id"], url=raw["url"], title=title, description=desc, price=price,
                photo="demo", city=raw["city"], posted_at=now - timedelta(days=days, hours=i % 12),
                seller_name=name, seller_since=since, seller_listings=nlist, seller_rating=rating,
                has_delivery=delivery, category=a["detected_category"], normalized_model=a["normalized_model"],
                is_bundle=a["is_bundle"], bundle_items=a["bundle_items"],
                bundle_separate_value=a["bundle_separate_value"] or (median if a["is_bundle"] else 0),
                condition_analysis=a["condition_analysis"], red_flags=a["red_flags"], green_flags=a["green_flags"],
                score=a["score"], score_breakdown=a["score_breakdown"], ai_summary=a["ai_summary"],
                target_bargain_price=a["target_bargain_price"], market_median=median,
                market_top_avg=round(median * 1.1), store_price=store, discount_pct=a["discount_pct"],
                source="demo"))
            added += 1
        # --- ринок готових ПК ---
        pcs = [
            ("Ігровий ПК Ryzen 5 2600 / RX 580 8GB / 16GB / SSD 480", "Ryzen 5 2600", "RX 580", "AM4", 9500, "sold_fast", 2, 2),
            ("Ігровий ПК Ryzen 5 3600 / GTX 1660 Super / 16GB / NVMe 512", "Ryzen 5 3600", "GTX 1660", "AM4", 13500, "sold_fast", 3, 3),
            ("ПК ігровий i5-10400F / RTX 2060 / 16GB DDR4 / SSD 512", "i5-10400F", "RTX 2060", "Intel", 15500, "sold_fast", 4, 4),
            ("Ігровий комп'ютер Ryzen 5 2600 / RX 580 / 16GB, скло RGB", "Ryzen 5 2600", "RX 580", "AM4", 10200, "sold_fast", 1, 1),
            ("Ігровий ПК Xeon E5-2666 v3 / RX 580 / 16GB / SSD", "Xeon E5-2666 v3", "RX 580", "Xeon", 8000, "sold_slow", 12, 12),
            ("ПК Ryzen 5 3600 / RX 6600 / 16GB / NVMe 1TB, скло", "Ryzen 5 3600", "RX 6600", "AM4", 17500, "sold_fast", 3, 3),
            ("Ігровий ПК i3-10100F / GTX 1650 / 16GB / SSD 480", "i3-10100F", "GTX 1650", "Intel", 9000, "sold_fast", 5, 5),
            ("Комп'ютер Xeon / GTX 1060 6GB / 16GB DDR4", "Xeon E5-2650 v3", "GTX 1060", "Xeon", 7500, "sold_slow", 10, 10),
            ("Ігровий ПК Ryzen 5 5600 / RTX 3060 / 16GB / 1TB", "Ryzen 5 5600", "RTX 3060", "AM4", 22000, "stale", 21, 0),
            ("ПК i7-8700 / GTX 1070 / 16GB / SSD, RGB корпус", "i7-8700", "GTX 1070", "Intel", 12500, "price_dropped", 9, 0),
            ("Ігровий ПК Ryzen 5 2600 / GTX 1060 / 16GB", "Ryzen 5 2600", "GTX 1060", "AM4", 8800, "sold_fast", 2, 2),
            ("ПК геймерський Ryzen 5 3600 / RTX 2060 / 16GB", "Ryzen 5 3600", "RTX 2060", "AM4", 15000, "sold_fast", 4, 4),
            ("Ігровий ПК Xeon E5-2650 v3 / RX 570 / 16GB DDR4", "Xeon E5-2650 v3", "RX 570", "Xeon", 7200, "stale", 18, 0),
            ("ПК Ryzen 5 2600 / RX 570 8GB / 16GB / SSD 480 скло", "Ryzen 5 2600", "RX 570", "AM4", 8500, "sold_fast", 3, 3),
            ("Ігровий ПК i5-10400F / GTX 1660 / 16GB / NVMe", "i5-10400F", "GTX 1660", "Intel", 12800, "sold_fast", 2, 2),
            ("ПК Ryzen 7 2700 / RX 580 / 16GB, скло RGB", "Ryzen 7 2700", "RX 580", "AM4", 10800, "sold_slow", 9, 9),
            ("Ігровий ПК Ryzen 5 3600 / RX 580 / 16GB / 512 NVMe", "Ryzen 5 3600", "RX 580", "AM4", 11500, "sold_fast", 2, 2),
            ("Комп'ютер i5-9400F / GTX 1660 Super / 16GB", "i5-9400F", "GTX 1660", "Intel", 12000, "price_dropped", 11, 0),
            ("Ігровий ПК Ryzen 5 5600 / RX 6600 / 16GB / 1TB скло", "Ryzen 5 5600", "RX 6600", "AM4", 18000, "active", 3, 0),
            ("ПК i3-10100F / RX 580 / 16GB / SSD 480", "i3-10100F", "RX 580", "Intel", 8900, "active", 2, 0),
            ("Ігровий ПК Ryzen 5 2600 / GTX 1660 Super / 16GB", "Ryzen 5 2600", "GTX 1660", "AM4", 12200, "active", 1, 0),
            ("ПК Xeon E5-2666 v3 / GTX 1070 / 16GB", "Xeon E5-2666 v3", "GTX 1070", "Xeon", 9500, "stale", 16, 0),
            ("Ігровий ПК Ryzen 5 3600 / GTX 1070 / 16GB / NVMe", "Ryzen 5 3600", "GTX 1070", "AM4", 12900, "sold_fast", 5, 5),
            ("ПК i5-10400F / RX 6600 / 16GB / 512", "i5-10400F", "RX 6600", "Intel", 16800, "active", 4, 0),
        ]
        for i, (title, cpu, gpu, platform, price, status, age, dts) in enumerate(pcs):
            first = now - timedelta(days=age + (3 if status.startswith("sold") else 0), hours=i)
            last = first + timedelta(days=age) if status.startswith("sold") else now - timedelta(days=1 if status == "stale" else 0)
            hist = [{"date": first.isoformat(), "price": price}]
            drops = 0
            if status in ("price_dropped", "stale") and i % 2 == 0:
                drops = 2
                hist.append({"date": (first + timedelta(days=5)).isoformat(), "price": price + 800})
                hist.append({"date": (first + timedelta(days=9)).isoformat(), "price": price + 400})
                hist = sorted(hist, key=lambda h: h["date"])
            s.add(PcListing(
                olx_id=f"demopc{i:03d}", url=f"https://www.olx.ua/d/uk/obyavlenie/demopc{i:03d}.html",
                title=title, description=f"{title}. RGB скло, SSD, тести є.", price=price, photo="",
                city=CITIES[i % len(CITIES)], gpu=gpu, cpu=cpu, platform=platform,
                ram="16GB DDR4", ssd="SSD 480-512", rgb_case=i % 3 != 0,
                first_seen=first, last_seen=last, price_history=hist, price_drops=drops,
                status=status, days_on_market=age, days_to_sell=dts, source="demo"))
        # --- довідник магазинних цін ---
        catalog = [
            ("ssd 512gb nvme", "SSD 512GB NVMe (Kingston NV2)", "SSD", 1350, "Rozetka"),
            ("ssd 1tb", "SSD 1TB SATA (Crucial BX500)", "SSD", 2100, "Telemart"),
            ("бж 500w", "БЖ 500W 80+ (Chieftec)", "Блоки живлення", 1400, "Rozetka"),
            ("бж 600w", "БЖ 600W 80+ Bronze (Chieftec Proton)", "Блоки живлення", 1750, "Hotline"),
            ("корпус скло matx", "Корпус mATX скло + 3 RGB", "Корпуси", 1450, "Rozetka"),
            ("корпус atx скло", "Корпус ATX скло + 4 RGB", "Корпуси", 2200, "Telemart"),
            ("кулер башня am4", "Кулер башня 4 теплотрубки AM4/1700", "Охолодження", 700, "Rozetka"),
            ("16gb ddr4 3200", "16GB (2x8) DDR4 3200 Kingston Fury", "RAM", 1400, "Hotline"),
            ("ryzen 5 5600", "Ryzen 5 5600 BOX (новий)", "CPU", 4300, "Telemart"),
            ("rx 6600", "RX 6600 8GB (нова)", "GPU", 7800, "Hotline"),
        ]
        for key, name, cat, price, src in catalog:
            existing=(await s.execute(select(StorePrice).where(StorePrice.model_key==key))).scalar_one_or_none()
            if not existing: s.add(StorePrice(model_key=key,name=name,category=cat,price=price,source='demo'))
        # --- демо-збірки ---
        s.add(Build(
            source="demo", name="Фліп #1 — Ryzen 2600 + RX 580", status="sold",
            parts=[
                {"slot": "Комплект", "name": "Ryzen 5 2600 + B450M + 16GB DDR4", "price": 3300, "seller": "Сергій"},
                {"slot": "GPU", "name": "RX 580 8GB Sapphire Nitro+", "price": 1950, "seller": "Олександр"},
                {"slot": "SSD", "name": "SSD 512GB NVMe (новий)", "price": 1350, "seller": "Магазин", "is_new": True},
                {"slot": "Блок живлення", "name": "БЖ 600W Bronze (новий)", "price": 1750, "seller": "Магазин", "is_new": True},
                {"slot": "Корпус", "name": "Корпус mATX скло RGB (новий)", "price": 1450, "seller": "Магазин", "is_new": True},
            ],
            delivery_cost=220, consumables=150, promo=100, sale_price_est=11500, sale_days_est=3,
            net_profit=1250, roi=14.9, score=8.7,
            actual_costs=[{"name": "Комплект AM4", "amount": 3200, "kind": "part"},
                          {"name": "RX 580", "amount": 1900, "kind": "part"},
                          {"name": "Нові SSD+БЖ+корпус", "amount": 4400, "kind": "part"},
                          {"name": "Доставки", "amount": 220, "kind": "delivery"},
                          {"name": "Розхідники", "amount": 150, "kind": "misc"},
                          {"name": "Комісія OLX", "amount": 250, "kind": "fee"}],
            actual_sale=11500, created_at=now - timedelta(days=12), sold_at=now - timedelta(days=6)))
        s.add(Build(
            source="demo", name="Фліп #2 — i5-10400F + GTX 1660S", status="on_sale",
            parts=[
                {"slot": "Комплект", "name": "i5-10400F + H510M", "price": 3100, "seller": "Олександр"},
                {"slot": "GPU", "name": "GTX 1660 Super MSI", "price": 3900, "seller": "Андрій"},
                {"slot": "RAM", "name": "16GB DDR4 3200", "price": 850, "seller": "Наталія"},
                {"slot": "SSD", "name": "SSD 512GB NVMe (новий)", "price": 1350, "seller": "Магазин", "is_new": True},
                {"slot": "Блок живлення", "name": "БЖ 600W (новий)", "price": 1750, "seller": "Магазин", "is_new": True},
                {"slot": "Корпус", "name": "Корпус скло RGB (новий)", "price": 1450, "seller": "Магазин", "is_new": True},
            ],
            delivery_cost=330, consumables=150, promo=0, sale_price_est=14500, sale_days_est=4,
            net_profit=1500, roi=12.0, score=8.2, actual_costs=[], actual_sale=0,
            created_at=now - timedelta(days=4)))
        await s.commit()
    await bus.emit({"type": "log", "level": "ok", "msg": f"Демо-дані завантажено: {added} лотів, 24 ПК ринку, 2 збірки"})
    return {"seeded": True, "listings": added}
