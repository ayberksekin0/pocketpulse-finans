"""
Geçmiş Fiyat Servisi
====================
Grafikler, mini grafikler (sparkline) ve "Ne olurdu?" hesaplayıcısı için gerçek geçmiş fiyatlar.

Kaynaklar (API anahtarı gerektirmez):
  • Kripto  → Binance /api/v3/klines
  • Diğer   → Yahoo Finance /v8/finance/chart (range + interval)
  • Gram altın → ons altın × USD/TRY ÷ 31,1035 (iki seri zamana göre eşleştirilir)
  • Çeyrek / yarım / tam altın → gram altın serisi × sikkedeki has altın
  • Yatırım fonları → TEFAS (günlük fiyat; 1 gün / 1 hafta seçilse de günlük noktalar gelir)

Sistemi yormamak için:
  • Her (sembol, aralık) sonucu bellekte önbelleklenir; süre aralığa göre değişir
    (1 gün: 5 dk, 1 hafta: 30 dk, 1 ay: 2 saat, 1 yıl ve 2 yıl: 12 saat).
  • Piyasa ekranındaki mini grafikler arka planda 10 dakikada bir toplu yenilenir;
    API isteği dış servise gitmez.
  • Kaynağa ulaşılamazsa önbellekteki son seri döner; hiç yoksa None (uç nokta 503 verir).
    Uydurma veri üretilmez.
"""
import bisect
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, List, Optional, Tuple

import requests

from backend.app.config import MARKET_HTTP_TIMEOUT, MARKET_OFFLINE
from backend.app.services import market

logger = logging.getLogger("pocketpulse.history")

# aralık → (Binance interval, limit), (Yahoo range, interval), önbellek süresi (sn)
RANGES: Dict[str, Tuple[Tuple[str, int], Tuple[str, str], int]] = {
    "1d": (("15m", 96), ("1d", "5m"), 5 * 60),
    "1w": (("1h", 168), ("5d", "30m"), 30 * 60),
    "1m": (("4h", 180), ("1mo", "1d"), 2 * 3600),
    "1y": (("1d", 365), ("1y", "1d"), 12 * 3600),
    # Yalnızca "Ne olurdu?" tarih seçimi için (grafikte kullanılmaz): günlük kapanışlarla son 2 yıl
    "2y": (("1d", 730), ("2y", "1d"), 12 * 3600),
}
MAX_LOOKBACK_DAYS = 730
SPARK_RANGE = "1d"
SPARK_POINTS = 48
SPARK_REFRESH_SECONDS = 600

Point = Tuple[int, float]  # (epoch milisaniye, fiyat)

_LOCK = threading.RLock()
_CACHE: Dict[Tuple[str, str], Tuple[float, List[Point]]] = {}
_SPARKS: Dict[str, List[float]] = {}
STATUS = {"last_spark_refresh": None}


# ------------------------------------------------------------------ Kaynaklar
def _parse_klines(rows) -> List[Point]:
    out: List[Point] = []
    for r in rows or []:
        try:
            out.append((int(r[0]), float(r[4])))  # açılış zamanı, kapanış fiyatı
        except (TypeError, ValueError, IndexError):
            continue
    return out


def _parse_chart(payload) -> List[Point]:
    try:
        result = (payload.get("chart", {}).get("result") or [None])[0]
        if not result:
            return []
        stamps = result.get("timestamp") or []
        closes = (((result.get("indicators") or {}).get("quote") or [{}])[0].get("close") or [])
    except (AttributeError, IndexError, TypeError):
        return []
    return [(int(t) * 1000, float(c)) for t, c in zip(stamps, closes) if c is not None and t is not None]


def _fetch_binance(symbol: str, rng: str) -> List[Point]:
    if not market._source_available("BINANCE"):
        return []
    interval, limit = RANGES[rng][0]
    for host in market.BINANCE_HOSTS:
        try:
            res = requests.get(f"{host}/api/v3/klines", params={"symbol": symbol, "interval": interval, "limit": limit},
                               headers=market._HTTP_HEADERS, timeout=MARKET_HTTP_TIMEOUT)
            if res.status_code == 200:
                return _parse_klines(res.json())
            if res.status_code == 400:
                return []
        except (market._NETWORK_ERRORS + (ValueError,)):
            continue
    return []


def _fetch_yahoo(symbol: str, rng: str) -> List[Point]:
    if not market._source_available("YAHOO"):
        return []
    y_range, interval = RANGES[rng][1]
    for host in market.YAHOO_HOSTS:
        try:
            res = requests.get(f"{host}/v8/finance/chart/{symbol}", params={"range": y_range, "interval": interval},
                               headers=market._HTTP_HEADERS, timeout=MARKET_HTTP_TIMEOUT)
            if res.status_code == 200:
                return _parse_chart(res.json())
            if res.status_code == 404:
                return []
        except (market._NETWORK_ERRORS + (ValueError,)):
            continue
    return []


def _combine_gram_gold(ounce: List[Point], usd: List[Point]) -> List[Point]:
    """Her ons altın noktası için o andaki (ya da hemen önceki) USD/TRY kuru kullanılır."""
    if not ounce or not usd:
        return []
    usd_times = [t for t, _ in usd]
    out: List[Point] = []
    for t, p in ounce:
        i = bisect.bisect_right(usd_times, t) - 1
        rate = usd[max(i, 0)][1]
        out.append((t, round(p * rate / market.TROY_OUNCE_GRAMS, 2)))
    return out


# TEFAS yalnızca belirli geriye bakış sürelerini (ay) kabul eder: 1, 3, 6, 12, 36, 60
_TEFAS_MONTHS = {"1d": 1, "1w": 1, "1m": 1, "1y": 12, "2y": 36}
_RANGE_DAYS = {"1d": 10, "1w": 8, "1m": 31, "1y": 366, "2y": 731}


def _fetch_tefas(symbol: str, rng: str) -> List[Point]:
    from datetime import datetime as _dt

    code = symbol[: -len(market.FUND_SUFFIX)]
    rows = market._tefas_rows(code, _TEFAS_MONTHS[rng]) or []
    # Fon fiyatı günde bir açıklanır: 1 günlük grafikte son 10 günün kapanışları gösterilir
    cutoff = time.time() - _RANGE_DAYS[rng] * 86_400
    out: List[Point] = []
    for r in rows:
        ts = _dt.strptime(r["date"], "%Y-%m-%d").replace(hour=18).timestamp()
        if ts >= cutoff:
            out.append((int(ts * 1000), r["price"]))
    return out


def _fetch(symbol: str, rng: str) -> List[Point]:
    if symbol in market.GOLD_COINS:
        factor = market.GOLD_COINS[symbol][1] * market.GOLD_PURITY_22K
        return [(t, round(p * factor, 2)) for t, p in (get_series(market.GRAM_GOLD, rng) or [])]
    if market.is_fund(symbol):
        return _fetch_tefas(symbol, rng)
    if symbol == market.GRAM_GOLD:
        return _combine_gram_gold(get_series("GC=F", rng) or [], get_series("USDTRY=X", rng) or [])
    return _fetch_binance(symbol, rng) if market.is_crypto(symbol) else _fetch_yahoo(symbol, rng)


# ------------------------------------------------------------------ Genel arayüz
def get_series(symbol: str, rng: str = "1d") -> Optional[List[Point]]:
    """Önbellekten ya da kaynaktan seri döndürür; hiç veri yoksa None."""
    sym = market.normalize_symbol(symbol)
    if rng not in RANGES:
        raise ValueError(rng)
    key = (sym, rng)
    ttl = RANGES[rng][2]
    with _LOCK:
        cached = _CACHE.get(key)
    if cached and time.time() - cached[0] < ttl:
        return cached[1]
    if MARKET_OFFLINE:
        return cached[1] if cached else None
    points = _fetch(sym, rng)
    if len(points) >= 2:
        with _LOCK:
            _CACHE[key] = (time.time(), points)
        return points
    return cached[1] if cached else None  # kaynak yoksa son bilinen seri


def with_live_tail(symbol: str, points: List[Point]) -> List[Point]:
    """Serinin sonuna anlık (bellekteki) fiyatı ekler; grafik her zaman güncel fiyatla biter."""
    q = market.get_quote(symbol, allow_fetch=False)
    if not q or not points:
        return points
    now_ms = int(time.time() * 1000)
    if now_ms - points[-1][0] < 60_000:
        return points[:-1] + [(now_ms, float(q["price"]))]
    return points + [(now_ms, float(q["price"]))]


def downsample(values: List[float], n: int) -> List[float]:
    if len(values) <= n:
        return values
    step = (len(values) - 1) / (n - 1)
    return [values[round(i * step)] for i in range(n)]


def refresh_sparklines() -> int:
    """Piyasa ekranındaki tüm sembollerin 1 günlük mini grafiklerini yeniler (arka plan görevi)."""
    symbols = [s for s in market.TICKER_SYMBOLS if s not in market.DERIVED_SYMBOLS]
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda s: (s, get_series(s, SPARK_RANGE)), symbols))
    # türetilenler en son: kaynak serileri önbellekte hazır olur
    results += [(s, get_series(s, SPARK_RANGE)) for s in [market.GRAM_GOLD, *market.GOLD_COINS]]
    count = 0
    with _LOCK:
        for sym, pts in results:
            if pts:
                _SPARKS[sym] = downsample([round(p, 6) for _, p in pts], SPARK_POINTS)
                count += 1
    if count:
        STATUS["last_spark_refresh"] = time.time()
    return count


def sparklines() -> Dict[str, List[float]]:
    with _LOCK:
        return dict(_SPARKS)


def reset_state_for_tests() -> None:
    with _LOCK:
        _CACHE.clear()
        _SPARKS.clear()
    STATUS["last_spark_refresh"] = None
