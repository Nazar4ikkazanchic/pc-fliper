"""Telegram-алерти про золоті лоти (ніколи не валять скан)."""
import httpx
import html

from .db import get_setting


async def send_telegram(text: str) -> tuple[bool, str]:
    token = await get_setting("telegram_token", "")
    chat_id = await get_setting("telegram_chat_id", "")
    if not token or not chat_id:
        return False, "Telegram не налаштовано (token/chat_id порожні)"
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(
                f"https://api.telegram.org/bot{token}/sendMessage",
                json={"chat_id": chat_id, "text": text, "parse_mode": "HTML",
                      "disable_web_page_preview": False},
            )
            if r.status_code == 200:
                return True, "Надіслано"
            return False, f"Telegram HTTP {r.status_code}: {r.text[:200]}"
    except Exception as e:
        return False, f"Помилка Telegram: {e}"


async def alert_gold(listing: dict):
    threshold = await get_setting("gold_threshold", 9.0)
    if listing.get("score", 0) < threshold:
        return
    text = (
        f"🏆 <b>Золотий лот {listing['score']:.1f}/10</b>\n"
        f"{html.escape(listing.get('title',''))}\n"
        f"💰 {listing.get('price',0):,.0f} грн | медіана OLX {listing.get('market_median',0):,.0f} грн\n"
        f"{html.escape(listing.get('ai_summary',''))}\n{html.escape(listing.get('url',''))}"
    ).replace(",", " ")
    await send_telegram(text)
