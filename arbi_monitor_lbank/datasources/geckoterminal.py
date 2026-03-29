from decimal import Decimal
from typing import Optional, Dict, Any
import requests

def _http_get_json(url: str, params: Optional[dict] = None, timeout: int = 5, retries: int = 2) -> dict:
    last_exc = None
    headers = {"User-Agent": "arbi-monitor/1.0", "accept": "application/json"}
    params = dict(params or {})
    for _ in range(retries + 1):
        try:
            r = requests.get(url, params=params, timeout=timeout, headers=headers)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            last_exc = e
    raise RuntimeError(f"GeckoTerminal: HTTP error: {last_exc}")

def _to_dec(x: Any) -> Optional[Decimal]:
    if x is None:
        return None
    try:
        return Decimal(str(x))
    except Exception:
        return None

def get_price_pool(network: str, pool_address: str, prefer_symbol: Optional[str] = None,
                   timeout: int = 5, retries: int = 2) -> Decimal:
    """
    Возвращает USD-цену токена из пула GeckoTerminal.
    Алгоритм:
      1) Пробуем вернуть цену строго по prefer_symbol (если символ реально приехал).
      2) Если символов нет/не совпали — если один из токенов выглядит как стейбл (~$1),
         возвращаем цену второго токена (обычно искомый alt, напр. BOMB).
      3) Иначе: mid price (price_usd), либо среднее из base/quote, либо доступную цену.
    """
    url = f"https://api.geckoterminal.com/api/v2/networks/{network}/pools/{pool_address}"
    # Просим прислать токены, но готовы к тому, что symbol может не прийти
    data = _http_get_json(url, params={"include": "base_token,quote_token"}, timeout=timeout, retries=retries)
    attrs: Dict[str, Any] = (data.get("data") or {}).get("attributes") or {}

    base = (attrs.get("base_token")  or {}) or {}
    quote = (attrs.get("quote_token") or {}) or {}
    base_sym  = (base.get("symbol")  or "").upper()
    quote_sym = (quote.get("symbol") or "").upper()

    base_usd  = _to_dec(attrs.get("base_token_price_usd"))
    quote_usd = _to_dec(attrs.get("quote_token_price_usd"))
    mid_usd   = _to_dec(attrs.get("price_usd"))

    # 1) Строгое совпадение символа (если действительно приехали символы)
    if prefer_symbol:
        ps = prefer_symbol.upper()
        if ps == base_sym and base_usd is not None:
            return base_usd
        if ps == quote_sym and quote_usd is not None:
            return quote_usd
        # не нашли символ — не падаем, идём к авто-детекту

    # 2) Авто-детект «стейбл vs не-стейбл»
    # если один из токенов в коридоре [0.8 .. 1.2] — считаем его стейблом и возвращаем цену другого
    def is_stable(x: Optional[Decimal]) -> bool:
        return (x is not None) and (Decimal("0.8") <= x <= Decimal("1.2"))

    if base_usd is not None and quote_usd is not None:
        if is_stable(base_usd) and not is_stable(quote_usd):
            return quote_usd
        if is_stable(quote_usd) and not is_stable(base_usd):
            return base_usd
        # если оба не стейблы или оба стейблы — попробуем mid
        if mid_usd is not None:
            return mid_usd
        # иначе вернём меньшую — чаще это альткоин, а не стейбл
        return min(base_usd, quote_usd)

    # 3) Фоллбеки
    if mid_usd is not None:
        return mid_usd
    if base_usd is not None:
        return base_usd
    if quote_usd is not None:
        return quote_usd

    raise RuntimeError("GeckoTerminal: USD price not found in pool payload")
