# -*- coding: utf-8 -*-
"""
Monitor: Kaia (GeckoTerminal pool) ↔ LBank
Вариант A: работаем с ДОЛЕЙ (0.05 = 5%).
CLI-параметры --interval/--threshold/--cooldown переопределяют config.py.
Формат сообщения — HTML (ссылки внутри текста).
"""

import time
import logging
import argparse
from decimal import Decimal
from typing import Optional

# .env — необязателен; если есть, подхватим
try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

# ---- Конфиг ----
from config import (
    GECKO_NETWORK,
    GECKO_POOL_ADDRESS,
    GECKO_TOKEN_SYMBOL,
    LBANK_SYMBOL,
    THRESHOLD_FRAC,   # доля, например Decimal("0.05")
    INTERVAL_SEC,
    COOLDOWN_SEC,
    USE_TELEGRAM,
    ALERTS_FILE,
    SECRETS_FILE,
)

# ---- Источники цен ----
# (адаптер GeckoTerminal должен уметь авто-детектить не-стейбл при отсутствии символов)
from datasources.geckoterminal import get_price_pool as gecko_price
from datasources.lbank import get_price as lbank_price

# ---- Telegram (внутри notifier/telegram.py включи parse_mode="HTML") ----
try:
    from arbi_monitor.notifier.telegram import send_telegram
except Exception:
    from notifier.telegram import send_telegram  # фоллбэк

# ---- Утилиты ----
try:
    from arbi_monitor.utils.common import now_utc_iso, append_alert_line
except Exception:
    from utils import now_utc_iso, append_alert_line


# ===== helpers =====
def percent_diff(a: Decimal, b: Decimal) -> Decimal:
    """Возвращает ДОЛЮ (0.033 = 3.3%), а не проценты."""
    low = min(a, b)
    high = max(a, b)
    if low <= 0:
        return Decimal("0")
    return (high - low) / low


def setup_logger() -> dict:
    fmt = logging.Formatter("%(asctime)s | %(levelname)s %(name)s | %(message)s")
    # app
    app = logging.getLogger("app")
    if not app.handlers:
        app.setLevel(logging.INFO)
        h = logging.StreamHandler()
        h.setFormatter(fmt)
        app.addHandler(h)
    # alerts
    alerts = logging.getLogger("alerts")
    if not alerts.handlers:
        alerts.setLevel(logging.WARNING)
        h2 = logging.StreamHandler()
        h2.setFormatter(fmt)
        alerts.addHandler(h2)
    return {"app": app, "alerts": alerts}


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--interval", type=int, help="секунды между циклами")
    p.add_argument("--threshold", type=float, help="порог спрэда (доля), напр. 0.05 = 5%")
    p.add_argument("--cooldown", type=int, help="таймаут алертов, сек")
    return p.parse_args()


def _esc(s: str) -> str:
    """Мини-экранирование для HTML parse_mode."""
    return (
        str(s)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


# ===== main =====
def main():
    logs = setup_logger()
    log = logs["app"]
    alog = logs["alerts"]

    args = parse_args()

    interval = args.interval if args.interval is not None else int(INTERVAL_SEC)
    threshold = Decimal(str(args.threshold)) if args.threshold is not None else Decimal(str(THRESHOLD_FRAC))
    cooldown_s = args.cooldown if args.cooldown is not None else int(COOLDOWN_SEC)

    print("[info] Старт мониторинга: Kaia (GeckoTerminal) ↔ LBank")
    print(f"[info] Kaia pool: {GECKO_NETWORK}/{GECKO_POOL_ADDRESS} | LBank: {LBANK_SYMBOL}")
    print(f"[info] Порог: {threshold*100:.2f}% | Интервал: {interval}s | Таймаут: {cooldown_s}s")

    kaia_link = f"https://www.geckoterminal.com/{GECKO_NETWORK}/pools/{GECKO_POOL_ADDRESS}"
    lbank_link = f"https://www.lbank.com/trade/{LBANK_SYMBOL}"

    last_alert_time: Optional[float] = None

    while True:
        try:
            # ЛЕВАЯ — GeckoTerminal (наш адаптер вернёт цену не-стейбла в USD)
            left = gecko_price(GECKO_NETWORK, GECKO_POOL_ADDRESS, prefer_symbol=GECKO_TOKEN_SYMBOL)
            # ПРАВАЯ — LBank
            right = lbank_price(LBANK_SYMBOL)

            spread = percent_diff(left, right)  # ДОЛЯ, например 0.053
            log.info(
                f"Kaia={left} | LBank={right} | Δ={(spread*100):.2f}% "
                f"(threshold={(threshold*100):.2f}%)"
            )

            now = time.time()
            can_alert = (last_alert_time is None) or (now - last_alert_time >= cooldown_s)

            if spread >= threshold and can_alert:
                # косметика: знак, абсолют и проценты
                diff_abs = left - right  # Decimal
                sign = "+" if diff_abs >= 0 else "−"
                abs_pct = spread * 100
                abs_usd = abs(diff_abs)

                direction = "Kaia DEX → LBank" if left > right else "LBank → Kaia DEX"

                # HTML-анкоры (красивые подписи со скрытым URL)
                kaia_anchor  = f'<a href="{_esc(kaia_link)}">Kaia пул</a>'
                lbank_anchor = f'<a href="{_esc(lbank_link)}">LBank спот</a>'

                msg_lines = [
                    f"🔥 BOMB спред ≥ {(threshold*100):.2f}%  ({abs_pct:.2f}%)",
                    "",
                    direction,
                    f"Цена Kaia: ${left:.15f}",
                    f"Цена LBank: ${right:.15f}",
                    "",
                    "🔗 Ссылки:",
                    f"• {kaia_anchor}",
                    f"• {lbank_anchor}",
                    f"⏳ Таймаут: {cooldown_s//60} мин",
                    "",
                    f"🕒 {now_utc_iso()} UTC",
                ]
                msg = "\n".join(msg_lines)

                append_alert_line(ALERTS_FILE, f"[ALERT {now_utc_iso()}]\n{msg}")
                alog.warning(msg)
                if USE_TELEGRAM:
                    # Внутри notifier/telegram.py должен быть parse_mode="HTML"
                    send_telegram(msg, secrets_file=SECRETS_FILE)
                last_alert_time = now

        except Exception as e:
            log.error(f"Ошибка цикла: {e}")

        time.sleep(interval)


if __name__ == "__main__":
    main()
