# config.py
from decimal import Decimal

# LEFT (DEX) — GeckoTerminal pool на Kaia
GECKO_NETWORK      = "kaia"
GECKO_POOL_ADDRESS = "0xe6face64967c6cdd53651d6ac97a04bc9ef305d6"
GECKO_TOKEN_SYMBOL = "BOMB"    # берём USD-цену именно токена BOMB из пула

# RIGHT (CEX) — LBank
LBANK_SYMBOL       = "bomb_usdt"

# Порог/тайминги
THRESHOLD_FRAC = Decimal("0.07")  # 5%
INTERVAL_SEC   = 10 * 60               # частота проверок (сек)
COOLDOWN_SEC   = 1800             # 30 мин

# Telegram
USE_TELEGRAM = True              # True — если хочешь включить отправку
ALERTS_FILE  = "alerts.txt"
SECRETS_FILE = "tg.json"          # JSON с токеном/чатом; dotenv к нему НЕ применять
