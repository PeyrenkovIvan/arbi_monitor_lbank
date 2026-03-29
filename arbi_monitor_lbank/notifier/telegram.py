# arbi_monitor/notifier/telegram.py
import requests
import sys
from typing import Optional

# get_secret читает токен/чат из tg.json
try:
    from arbi_monitor.utils.secrets import get_secret
except Exception:
    from utils import get_secret  # фоллбэк, если запускаешь из корня


def send_telegram(
    text: str,
    secrets_file: str = "tg.json",
    timeout: int = 5,
    token: Optional[str] = None,
    chat_id: Optional[str] = None,
) -> None:
    token = token or get_secret(secrets_file, "TELEGRAM_TOKEN")
    chat_id = chat_id or get_secret(secrets_file, "TELEGRAM_CHAT_ID")

    if not token or not chat_id:
        print("[tg] missing TELEGRAM_TOKEN or TELEGRAM_CHAT_ID", file=sys.stderr)
        return

    url = f"https://api.telegram.org/bot{token}/sendMessage"

    # ВАЖНО: без parse_mode — никаких ошибок из-за подчёркиваний в URL/символах
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }

    try:
        r = requests.post(url, data=payload, timeout=timeout)
        if r.status_code >= 400:
            print(f"[tg] error {r.status_code}: {r.text}", file=sys.stderr)
        r.raise_for_status()
    except Exception as e:
        print(f"[tg] send failed: {e}", file=sys.stderr)
