# datasources/lbank.py
from decimal import Decimal, InvalidOperation
import requests

PUBLIC_BASES = ["https://api.lbkex.com", "https://api.lbank.info"]

def _http_get_json(path: str, params=None, timeout: int = 5, retries: int = 2) -> dict:
    last_exc = None
    headers = {"User-Agent": "arbi-monitor/1.0"}
    for _ in range(retries + 1):
        for base in PUBLIC_BASES:
            try:
                r = requests.get(base + path, params=params, timeout=timeout, headers=headers)
                r.raise_for_status()
                return r.json()
            except Exception as e:
                last_exc = e
                continue
    raise RuntimeError(f"LBank HTTP error: {last_exc}")

def get_price(symbol: str, timeout: int = 5, retries: int = 2) -> Decimal:
    """
    Get latest price from LBank public REST.
    Prefer v2 supplement ticker/price; fallback to 24hr ticker.
    Symbol must be lowercase like 'bomb_usdt'.
    """
    sym = symbol.lower()

    # v2 supplement ticker/price
    try:
        data = _http_get_json("/v2/supplement/ticker/price.do", {"symbol": sym}, timeout, retries)
        # expected: {"symbol":"bomb_usdt","price":"0.0123"}
        price = data.get("price")
        if price is None:
            # sometimes return list
            if isinstance(data, dict) and "data" in data and isinstance(data["data"], list) and data["data"]:
                price = data["data"][0].get("price")
        if price is not None:
            return Decimal(str(price))
    except Exception:
        pass

    # fallback to 24hr ticker
    data = _http_get_json("/v2/ticker/24hr.do", {"symbol": sym}, timeout, retries)
    # expected: {"symbol":"bomb_usdt","ticker": {"latest":"0.0123", ...}} or {"data":[{"symbol":"...","ticker":{...}}]}
    ticker = None
    if isinstance(data, dict):
        ticker = data.get("ticker")
        if ticker is None and "data" in data and isinstance(data["data"], list) and data["data"]:
            ticker = data["data"][0].get("ticker")
    if not ticker:
        raise RuntimeError(f"LBank: no ticker in response: {data!r}")
    latest = ticker.get("latest") or ticker.get("close") or ticker.get("newPrice")
    if not latest:
        raise RuntimeError(f"LBank: no price field in ticker: {ticker!r}")
    try:
        return Decimal(str(latest))
    except (InvalidOperation, ValueError) as e:
        raise RuntimeError(f"LBank: invalid price {latest!r}: {e}")
