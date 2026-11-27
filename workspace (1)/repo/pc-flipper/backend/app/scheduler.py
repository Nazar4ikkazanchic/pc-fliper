"""Daily local-time snapshot; only runs while the application is running."""
import asyncio
from datetime import datetime
from .db import all_settings, set_setting
from .events import bus
from . import scraper

async def scheduler_loop():
    while True:
        try:
            s = await all_settings()
            now = datetime.now()
            today = now.date().isoformat()
            if (s['market_schedule_enabled'] and now.hour >= int(s['market_schedule_hour'])
                and s['market_last_run'] != today and not scraper.scan_state['market']['running']):
                await set_setting('market_last_run', today)
                await bus.emit({'type':'log','msg':'Щоденний зліпок ринку за розкладом'})
                await scraper.run_market_scan(s['market_min_listings'],s['market_price_min'],s['market_price_max'])
        except asyncio.CancelledError: raise
        except Exception as exc:
            await bus.emit({'type':'log','level':'warn','msg':f'Планувальник: {type(exc).__name__}'})
        await asyncio.sleep(30)
