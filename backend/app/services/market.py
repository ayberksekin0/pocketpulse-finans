"""
Canlı Piyasa Verisi ve Döviz Kuru Servisi
=========================================
Kaynaklar (API anahtarı gerektirmez):
  • Kripto paralar         → Binance (tek toplu istekle tüm kriptolar)
  • Döviz / altın / hisse  → Yahoo Finance (BIST hisseleri ~15 dk gecikmelidir)
  • Gram altın (TL)        → ons altın × USD/TRY ÷ 31,1035 (türetilmiş)
  • Çeyrek / yarım / tam   → gram altın × sikkedeki has altın miktarı (22 ayar; işçilik hariç)
  • Yatırım fonları        → TEFAS (tefas.gov.tr; günlük fiyat, ör. TZL, ZBJ)

Sistemi en az yoracak şekilde çalışır:
  1) Arka plan görevi (services/scheduler.py) fiyatları düzenli aralıklarla çeker:
     kripto 30 sn'de bir (tek istek), diğerleri 90 sn'de bir.
  2) Çekilen fiyatlar bellekte tutulur VE veritabanına (market_prices) yazılır;
     sunucu yeniden başlasa bile son gerçek fiyatlar kaybolmaz.
  3) API istekleri dış servise gitmez, bellekteki son fiyatı anında döndürür.
     Yalnızca daha önce hiç sorgulanmamış bir sembol ilk kez istendiğinde dış servise gidilir.
  4) Bir kaynağa ulaşılamazsa 60 sn boyunca denenmez (devre kesici); API donmaz.

Her fiyat yanıtında şeffaflık alanları bulunur:
  source     : BINANCE | YAHOO_FINANCE | DERIVED | OFFLINE_REFERENCE
  is_live    : son 10 dk içinde gerçek kaynaktan güncellendiyse true
  updated_at : fiyatın kaynaktan alındığı an (UTC)
"""
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

import requests

from backend.app.config import (
    BASE_CURRENCY, MARKET_HTTP_TIMEOUT, MARKET_OFFLINE, MARKET_SOURCE_COOLDOWN_SECONDS,
    MARKET_STALE_AFTER_SECONDS,
)

logger = logging.getLogger("pocketpulse.market")

# --------------------------------------------------------------- Sabitler
# İnternet hiç yokken (ve daha önce hiç gerçek fiyat alınmamışken) kullanılan referans
# değerler: (ad, tür, para birimi, fiyat, 24s değişim %). Gerçek veri gelince kullanılmaz.
REFERENCE_PRICES: Dict[str, Tuple[str, str, str, float, float]] = {
    "BTCUSDT": ("Bitcoin", "CRYPTO", "USD", 83800.0, 1.85),
    "ETHUSDT": ("Ethereum", "CRYPTO", "USD", 3150.0, 2.10),
    "SOLUSDT": ("Solana", "CRYPTO", "USD", 145.0, 3.40),
    "AVAXUSDT": ("Avalanche", "CRYPTO", "USD", 28.5, -0.80),
    "BNBUSDT": ("BNB", "CRYPTO", "USD", 590.0, 0.95),
    "XRPUSDT": ("XRP", "CRYPTO", "USD", 0.62, 0.40),
    "DOGEUSDT": ("Dogecoin", "CRYPTO", "USD", 0.16, -1.10),
    "USDTRY=X": ("Dolar / Türk Lirası", "FOREX", "TRY", 41.80, 0.15),
    "EURTRY=X": ("Euro / Türk Lirası", "FOREX", "TRY", 48.60, 0.22),
    "GBPTRY=X": ("İngiliz Sterlini / Türk Lirası", "FOREX", "TRY", 55.90, 0.18),
    "EURUSD=X": ("Euro / Dolar Paritesi", "FOREX", "USD", 1.16, 0.05),
    "GC=F": ("Altın (Ons / USD)", "COMMODITY", "USD", 2680.0, 0.65),
    "SI=F": ("Gümüş (Ons / USD)", "COMMODITY", "USD", 31.50, 1.15),
    "CL=F": ("Ham Petrol (Varil / USD)", "COMMODITY", "USD", 72.80, -1.20),
    "AAPL": ("Apple Inc.", "STOCK", "USD", 228.0, 1.45),
    "MSFT": ("Microsoft Corp.", "STOCK", "USD", 420.0, 0.85),
    "NVDA": ("NVIDIA Corp.", "STOCK", "USD", 138.0, 2.90),
    "TSLA": ("Tesla Inc.", "STOCK", "USD", 240.0, -1.50),
    "THYAO.IS": ("Türk Hava Yolları", "STOCK", "TRY", 315.0, 2.30),
    "ASELS.IS": ("Aselsan Elektronik", "STOCK", "TRY", 64.50, 1.10),
    "EREGL.IS": ("Ereğli Demir Çelik", "STOCK", "TRY", 48.20, -0.40),
}

GRAM_GOLD = "GRAMALTIN"
TROY_OUNCE_GRAMS = 31.1034768

# Ziynet altın sikkeleri: 22 ayar (0,916 saflık). Fiyat = içerdiği has altın × gram altın.
# Kuyumcu satış fiyatına eklenen işçilik farkı dahil değildir.
GOLD_PURITY_22K = 0.916
GOLD_COINS: Dict[str, Tuple[str, float]] = {
    "CEYREKALTIN": ("Çeyrek Altın", 1.754),
    "YARIMALTIN": ("Yarım Altın", 3.508),
    "TAMALTIN": ("Tam Altın", 7.016),
}
DERIVED_SYMBOLS = {GRAM_GOLD, *GOLD_COINS}

# TEFAS yatırım fonları: sistemde "KOD.FON" olarak tutulur (ABD hisseleriyle karışmasın diye)
FUND_SUFFIX = ".FON"
KNOWN_FUNDS: Dict[str, str] = {
    "TZL.FON": "Ziraat Portföy Para Piyasası (TL) Fonu",
    "ZBJ.FON": "Ziraat Portföy Başak Para Piyasası (TL) Fonu",
}
TEFAS_URL = "https://www.tefas.gov.tr/api/funds/fonFiyatBilgiGetir"
FUND_REFRESH_SECONDS = 30 * 60   # fon fiyatı günde bir kez açıklanır; yarım saatte bir bakmak yeterli

CRYPTO_BASES = {"BTC", "ETH", "SOL", "AVAX", "BNB", "XRP", "DOGE", "ADA", "DOT", "TRX", "LINK", "LTC"}
CRYPTO_NAMES = {k: v[0] for k, v in REFERENCE_PRICES.items() if v[1] == "CRYPTO"}

# Piyasa ekranında gösterilen ve sürekli takip edilen semboller
TICKER_SYMBOLS = [
    "BTCUSDT", "ETHUSDT", "SOLUSDT", "AVAXUSDT", "BNBUSDT",
    "USDTRY=X", "EURTRY=X", "GBPTRY=X", "EURUSD=X",
    GRAM_GOLD, "CEYREKALTIN", "YARIMALTIN", "TAMALTIN", "GC=F", "SI=F", "CL=F",
    "AAPL", "MSFT", "NVDA", "TSLA", "THYAO.IS", "ASELS.IS", "EREGL.IS",
    "TZL.FON", "ZBJ.FON",
]
FX_SYMBOLS = {"USD": "USDTRY=X", "EUR": "EURTRY=X", "GBP": "GBPTRY=X"}

BINANCE_HOSTS = ["https://api.binance.com", "https://data-api.binance.vision"]
YAHOO_HOSTS = ["https://query1.finance.yahoo.com", "https://query2.finance.yahoo.com"]
_HTTP_HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) PocketPulse/3.0"}
_NETWORK_ERRORS = (requests.exceptions.ConnectionError, requests.exceptions.Timeout)
LIVE_SOURCES = {"BINANCE", "YAHOO_FINANCE", "TEFAS"}

# ------------------------------------------------------------ Bellek durumu
_LOCK = threading.RLock()
_PRICES: Dict[str, Dict[str, Any]] = {}       # sembol → fiyat (+ "_ts": alınma zamanı, epoch)
_ON_DEMAND: Set[str] = set()                  # kullanıcıların sorguladığı ek semboller
_NOT_FOUND: Dict[str, float] = {}              # bulunamayan semboller (60 sn tekrar denenmez)
_FUND_FETCHED: Dict[str, float] = {}           # fon → son TEFAS sorgu zamanı
_SOURCE_DOWN_UNTIL: Dict[str, float] = {}
STATUS: Dict[str, Any] = {"last_fast_refresh": None, "last_slow_refresh": None}


# ================================================================ Yardımcılar
def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _fold(text: str) -> str:
    """Türkçe harfleri sadeleştirip küçültür: 'Türk Hava Yolları' → 'turkhavayollari'."""
    t = text.strip().replace("İ", "i").replace("I", "ı").lower()
    for src, dst in (("ı", "i"), ("ş", "s"), ("ğ", "g"), ("ü", "u"), ("ö", "o"), ("ç", "c")):
        t = t.replace(src, dst)
    return "".join(ch for ch in t if ch.isalnum())


# Kullanıcının yazabileceği Türkçe / gündelik adlar → sembol
ALIASES: Dict[str, str] = {
    "dolar": "USDTRY=X", "usd": "USDTRY=X", "abddolari": "USDTRY=X", "dolartl": "USDTRY=X", "usdtry": "USDTRY=X",
    "euro": "EURTRY=X", "avro": "EURTRY=X", "eur": "EURTRY=X", "eurtry": "EURTRY=X",
    "sterlin": "GBPTRY=X", "ingilizsterlini": "GBPTRY=X", "pound": "GBPTRY=X", "gbp": "GBPTRY=X", "gbptry": "GBPTRY=X",
    "parite": "EURUSD=X", "eurusd": "EURUSD=X",
    "altin": GRAM_GOLD, "gramaltin": GRAM_GOLD, "gram": GRAM_GOLD,
    "ceyrek": "CEYREKALTIN", "ceyrekaltin": "CEYREKALTIN", "yarim": "YARIMALTIN", "yarimaltin": "YARIMALTIN",
    "tam": "TAMALTIN", "tamaltin": "TAMALTIN", "tamlik": "TAMALTIN",
    "tzl": "TZL.FON", "zbj": "ZBJ.FON", "basak": "ZBJ.FON", "ziraatbasak": "ZBJ.FON",
    "basakparapiyasasi": "ZBJ.FON", "ziraatbasakparapiyasasifonu": "ZBJ.FON",
    "ziraatparapiyasasi": "TZL.FON", "ziraatparapiyasasifonu": "TZL.FON", "parapiyasasifonu": "TZL.FON",
    "onsaltin": "GC=F", "ons": "GC=F", "gold": "GC=F", "xau": "GC=F",
    "gumus": "SI=F", "silver": "SI=F", "petrol": "CL=F", "hampetrol": "CL=F", "brent": "CL=F", "oil": "CL=F",
    "bitcoin": "BTCUSDT", "ethereum": "ETHUSDT", "eter": "ETHUSDT", "solana": "SOLUSDT", "avalanche": "AVAXUSDT",
    "dogecoin": "DOGEUSDT", "ripple": "XRPUSDT", "cardano": "ADAUSDT", "binancecoin": "BNBUSDT",
    "apple": "AAPL", "microsoft": "MSFT", "nvidia": "NVDA", "tesla": "TSLA", "google": "GOOGL", "alphabet": "GOOGL",
    "amazon": "AMZN", "meta": "META", "facebook": "META", "netflix": "NFLX",
    "thy": "THYAO.IS", "turkhavayollari": "THYAO.IS", "aselsan": "ASELS.IS", "eregli": "EREGL.IS",
    "ereglidemircelik": "EREGL.IS", "garanti": "GARAN.IS", "akbank": "AKBNK.IS", "koc": "KCHOL.IS",
    "kocholding": "KCHOL.IS", "sabanci": "SAHOL.IS", "bim": "BIMAS.IS", "turkcell": "TCELL.IS", "tupras": "TUPRS.IS",
    "isbankasi": "ISCTR.IS", "yapikredi": "YKBNK.IS", "fordotosan": "FROTO.IS", "pegasus": "PGSUS.IS",
}


def normalize_symbol(symbol: str) -> str:
    """'btc', 'BTC/USDT', 'btc-usdt' → 'BTCUSDT'; 'aapl' → 'AAPL'; 'gram altın' → 'GRAMALTIN'; 'dolar' → 'USDTRY=X'."""
    alias = ALIASES.get(_fold(symbol))
    if alias:
        return alias
    s = symbol.strip().upper().replace(" ", "")
    if s in {"GRAMALTIN", "GRAMALTİN", "GRAM-ALTIN", "GRAM-ALTİN", "XAUTRYG", "GAU"}:
        return GRAM_GOLD
    if s.endswith(FUND_SUFFIX) and 3 <= len(s) - len(FUND_SUFFIX) <= 5:
        return s
    if s in CRYPTO_BASES:
        return f"{s}USDT"
    if "/" in s or ("-" in s and s.replace("-", "").endswith("USDT")):
        s = s.replace("/", "").replace("-", "")
    return s


def _looks_like_bist(symbol: str) -> bool:
    return symbol.isalpha() and 4 <= len(symbol) <= 6 and not is_crypto(symbol)


def is_crypto(symbol: str) -> bool:
    return symbol.endswith("USDT")


def is_fund(symbol: str) -> bool:
    return symbol.endswith(FUND_SUFFIX)


def _looks_like_fund_code(symbol: str) -> bool:
    """TEFAS fon kodları 3 karakterdir (ör. TZL, ZBJ, AFT)."""
    return len(symbol) == 3 and symbol.isalnum() and symbol.upper() not in CRYPTO_BASES


def _source_available(source: str) -> bool:
    return time.time() >= _SOURCE_DOWN_UNTIL.get(source, 0.0)


def _mark_source_down(source: str) -> None:
    if _source_available(source):
        logger.warning("%s kaynağına ulaşılamadı; %s sn sonra tekrar denenecek.", source,
                       MARKET_SOURCE_COOLDOWN_SECONDS)
    _SOURCE_DOWN_UNTIL[source] = time.time() + MARKET_SOURCE_COOLDOWN_SECONDS


def _view(q: Dict[str, Any]) -> Dict[str, Any]:
    """Bellekteki kaydı API yanıtına dönüştürür (canlılık bilgisi eklenir)."""
    ts = q.get("_ts", time.time())
    out = {k: v for k, v in q.items() if not k.startswith("_")}
    stale_after = FUND_REFRESH_SECONDS + MARKET_STALE_AFTER_SECONDS if q.get("source") == "TEFAS" else MARKET_STALE_AFTER_SECONDS
    out["is_live"] = q.get("source") in LIVE_SOURCES and (time.time() - ts) <= stale_after
    out["updated_at"] = _iso(ts)
    return out


def _round_price(price: float) -> float:
    return round(price, 6 if abs(price) < 1 else 4 if abs(price) < 100 else 2)


# ============================================================ Dış kaynaklar
def _parse_binance(d: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    try:
        symbol = d["symbol"]
        price = float(d["lastPrice"])
        if price <= 0:
            return None
        return {
            "symbol": symbol,
            "name": CRYPTO_NAMES.get(symbol, symbol[:-4] if symbol.endswith("USDT") else symbol),
            "asset_type": "CRYPTO",
            "currency": "USD",
            "price": _round_price(price),
            "change_24h": round(float(d.get("priceChangePercent", 0.0)), 2),
            "change_amount": _round_price(float(d.get("priceChange", 0.0))),
            "high_24h": _round_price(float(d.get("highPrice", price))),
            "low_24h": _round_price(float(d.get("lowPrice", price))),
            "source": "BINANCE",
        }
    except (KeyError, TypeError, ValueError):
        return None


def fetch_binance(symbols: List[str]) -> List[Dict[str, Any]]:
    """Kripto fiyatlarını tek istekte (toplu) çeker. Geçersiz sembol varsa tek tek dener."""
    if not symbols or not _source_available("BINANCE"):
        return []
    for host in BINANCE_HOSTS:
        try:
            params = ({"symbols": json.dumps(symbols, separators=(",", ":"))} if len(symbols) > 1
                      else {"symbol": symbols[0]})
            res = requests.get(f"{host}/api/v3/ticker/24hr", params=params,
                               headers=_HTTP_HEADERS, timeout=MARKET_HTTP_TIMEOUT)
            if res.status_code == 200:
                data = res.json()
                rows = data if isinstance(data, list) else [data]
                return [q for q in (_parse_binance(r) for r in rows) if q]
            if res.status_code == 400:
                # Listede Binance'te olmayan bir sembol var → tek tek dene
                if len(symbols) > 1:
                    result: List[Dict[str, Any]] = []
                    for s in symbols:
                        result.extend(fetch_binance([s]))
                    return result
                return []
            # 403/451 (bölge kısıtı) veya 429/5xx → diğer adresi dene
        except (_NETWORK_ERRORS + (ValueError,)):
            continue
    _mark_source_down("BINANCE")
    return []


def _guess_asset_type(symbol: str, instrument_type: str) -> str:
    if symbol.endswith("=X") or instrument_type == "CURRENCY":
        return "FOREX"
    if symbol.endswith("=F") or instrument_type == "FUTURE":
        return "COMMODITY"
    if instrument_type == "CRYPTOCURRENCY":
        return "CRYPTO"
    return "STOCK"


def _parse_yahoo(symbol: str, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    try:
        result = (payload.get("chart", {}).get("result") or [None])[0]
        if not result:
            return None
        meta = result.get("meta", {})
        price = meta.get("regularMarketPrice")
        if price is None:
            return None
        price = float(price)
        prev = meta.get("previousClose") or meta.get("chartPreviousClose")
        # range=5d ile gelen günlük kapanışlardan bir önceki günün kapanışı (daha doğru 24s değişim)
        closes = (((result.get("indicators") or {}).get("quote") or [{}])[0].get("close") or [])
        closes = [c for c in closes if c is not None]
        if len(closes) >= 2:
            prev = closes[-2]
        prev = float(prev or price)
        ref = REFERENCE_PRICES.get(symbol)
        return {
            "symbol": symbol,
            "name": ref[0] if ref else (meta.get("longName") or meta.get("shortName") or symbol),
            "asset_type": ref[1] if ref else _guess_asset_type(symbol, meta.get("instrumentType", "")),
            "currency": (meta.get("currency") or "USD").upper(),
            "price": _round_price(price),
            "change_24h": round((price - prev) / prev * 100.0, 2) if prev else 0.0,
            "change_amount": _round_price(price - prev),
            "high_24h": _round_price(float(meta.get("regularMarketDayHigh") or price)),
            "low_24h": _round_price(float(meta.get("regularMarketDayLow") or price)),
            "source": "YAHOO_FINANCE",
        }
    except (KeyError, TypeError, ValueError, ZeroDivisionError, IndexError, AttributeError):
        return None


def fetch_yahoo(symbol: str) -> Optional[Dict[str, Any]]:
    if not _source_available("YAHOO"):
        return None
    network_failed = True
    for host in YAHOO_HOSTS:
        try:
            res = requests.get(f"{host}/v8/finance/chart/{symbol}", params={"interval": "1d", "range": "5d"},
                               headers=_HTTP_HEADERS, timeout=MARKET_HTTP_TIMEOUT)
            network_failed = False
            if res.status_code == 200:
                return _parse_yahoo(symbol, res.json())
            if res.status_code == 404:
                return None  # sembol yok
        except _NETWORK_ERRORS:
            continue
        except ValueError:
            network_failed = False
            continue
    if network_failed:
        _mark_source_down("YAHOO")
    return None


def _tefas_rows(code: str, months: int) -> Optional[List[Dict[str, Any]]]:
    """TEFAS'tan bir fonun günlük fiyatları (eskiden yeniye). Ulaşılamazsa None, fon yoksa []."""
    if not _source_available("TEFAS"):
        return None
    try:
        res = requests.post(TEFAS_URL, json={"fonKodu": code.upper(), "dil": "TR", "periyod": months},
                            headers={**_HTTP_HEADERS, "Accept": "application/json, text/plain, */*",
                                     "Origin": "https://www.tefas.gov.tr", "Referer": "https://www.tefas.gov.tr/"},
                            timeout=MARKET_HTTP_TIMEOUT + 4)
    except _NETWORK_ERRORS:
        _mark_source_down("TEFAS")
        return None
    if res.status_code != 200:
        if res.status_code >= 500 or res.status_code in (403, 429):
            _mark_source_down("TEFAS")
            return None
        return []
    try:
        body = res.json()
    except ValueError:
        return None
    rows = []
    for r in (body.get("resultList") if isinstance(body, dict) else None) or []:
        try:
            day = str(r.get("tarih"))[:10]
            datetime.strptime(day, "%Y-%m-%d")
            fiyat = float(r.get("fiyat"))
            if fiyat > 0:
                rows.append({"date": day, "price": fiyat, "name": r.get("fonUnvan") or ""})
        except (TypeError, ValueError):
            continue
    rows.sort(key=lambda x: x["date"])
    return rows


def _tr_title(text: str) -> str:
    """'ZİRAAT PORTFÖY PARA PİYASASI (TL) FONU' → 'Ziraat Portföy Para Piyasası (TL) Fonu' (Türkçe harf kuralıyla)."""
    def low(w: str) -> str:
        return w.replace("I", "ı").replace("İ", "i").lower()

    def cap(w: str) -> str:
        if (w.startswith("(") and w.endswith(")")) or w in {"BIST", "ABD", "KYD", "ESG", "TL", "USD", "EUR", "BYF"}:
            return w  # (TL), BIST gibi kısaltmalar olduğu gibi kalır
        w = low(w)
        if not w:
            return w
        first = {"i": "İ", "ı": "I"}.get(w[0], w[0].upper())
        return first + w[1:]

    return " ".join(cap(w) for w in text.split())


def fetch_tefas(symbol: str) -> Optional[Dict[str, Any]]:
    """Bir fonun son açıklanan fiyatı ve bir önceki güne göre değişimi."""
    code = symbol[: -len(FUND_SUFFIX)] if is_fund(symbol) else symbol
    rows = _tefas_rows(code, 1)
    _FUND_FETCHED[f"{code.upper()}{FUND_SUFFIX}"] = time.time()
    if not rows:
        return None
    last = rows[-1]
    prev = rows[-2]["price"] if len(rows) >= 2 else last["price"]
    price = last["price"]
    sym = f"{code.upper()}{FUND_SUFFIX}"
    title = str(last["name"]).strip()
    return {
        "symbol": sym,
        "name": KNOWN_FUNDS.get(sym) or (_tr_title(title) if title.isupper() else title) or code.upper(),
        "asset_type": "FUND", "currency": "TRY",
        "price": round(price, 6),
        "change_24h": round((price - prev) / prev * 100.0, 4) if prev else 0.0,
        "change_amount": round(price - prev, 6),
        "high_24h": round(price, 6), "low_24h": round(price, 6),
        "source": "TEFAS", "price_date": last["date"],
    }


def fetch_live(symbol: str) -> Optional[Dict[str, Any]]:
    if is_fund(symbol):
        return fetch_tefas(symbol)
    if is_crypto(symbol):
        rows = fetch_binance([symbol])
        return rows[0] if rows else None
    return fetch_yahoo(symbol)


# ============================================================ Bellek + veritabanı
def _store(quotes: Iterable[Optional[Dict[str, Any]]], persist: bool = True) -> int:
    now = time.time()
    stamped = [dict(q, _ts=now) for q in quotes if q]
    if not stamped:
        return 0
    with _LOCK:
        for q in stamped:
            _PRICES[q["symbol"]] = q
    if persist:
        _persist(stamped)
    return len(stamped)


def _persist(quotes: List[Dict[str, Any]]) -> None:
    """Fiyatları veritabanına yazar (upsert). Hata olursa API'yi etkilemez."""
    from backend.app import models
    from backend.app.database import SessionLocal

    try:
        with SessionLocal() as db:
            for q in quotes:
                db.merge(models.MarketPrice(
                    symbol=q["symbol"], name=str(q["name"])[:120], asset_type=q["asset_type"],
                    currency=q["currency"], price=q["price"], change_24h=q.get("change_24h", 0.0),
                    change_amount=q.get("change_amount", 0.0), high_24h=q.get("high_24h"),
                    low_24h=q.get("low_24h"), source=q["source"],
                    fetched_at=datetime.fromtimestamp(q["_ts"], tz=timezone.utc).replace(tzinfo=None),
                ))
            db.commit()
    except Exception as exc:  # pragma: no cover - savunma amaçlı
        logger.warning("Fiyatlar veritabanına yazılamadı: %s", exc)


def load_from_database() -> int:
    """Açılışta son bilinen gerçek fiyatları veritabanından belleğe yükler."""
    from backend.app import models
    from backend.app.database import SessionLocal

    try:
        with SessionLocal() as db:
            rows = db.query(models.MarketPrice).all()
    except Exception:
        return 0
    with _LOCK:
        for r in rows:
            _PRICES[r.symbol] = {
                "symbol": r.symbol, "name": r.name, "asset_type": r.asset_type, "currency": r.currency,
                "price": r.price, "change_24h": r.change_24h, "change_amount": r.change_amount,
                "high_24h": r.high_24h if r.high_24h is not None else r.price,
                "low_24h": r.low_24h if r.low_24h is not None else r.price,
                "source": r.source,
                "_ts": r.fetched_at.replace(tzinfo=timezone.utc).timestamp(),
            }
    return len(rows)


def _reference_quote(symbol: str) -> Optional[Dict[str, Any]]:
    ref = REFERENCE_PRICES.get(symbol)
    if not ref:
        return None
    name, a_type, cur, price, chg = ref
    return {
        "symbol": symbol, "name": name, "asset_type": a_type, "currency": cur, "price": price,
        "change_24h": chg, "change_amount": round(price * chg / 100.0, 4),
        "high_24h": price, "low_24h": price, "source": "OFFLINE_REFERENCE",
        "is_live": False, "updated_at": _iso(time.time()),
    }


def _gram_gold(allow_fetch: bool) -> Optional[Dict[str, Any]]:
    ounce = get_quote("GC=F", allow_fetch)
    usd = get_quote("USDTRY=X", allow_fetch)
    if not ounce or not usd:
        return None
    price = ounce["price"] * usd["price"] / TROY_OUNCE_GRAMS
    change = ((1 + ounce["change_24h"] / 100) * (1 + usd["change_24h"] / 100) - 1) * 100
    reference = "OFFLINE_REFERENCE" in (ounce["source"], usd["source"])
    return {
        "symbol": GRAM_GOLD, "name": "Gram Altın (TL)", "asset_type": "COMMODITY", "currency": "TRY",
        "price": round(price, 2), "change_24h": round(change, 2),
        "change_amount": round(price - price / (1 + change / 100), 2),
        "high_24h": round(price, 2), "low_24h": round(price, 2),
        "source": "OFFLINE_REFERENCE" if reference else "DERIVED",
        "is_live": ounce["is_live"] and usd["is_live"],
        "updated_at": min(ounce["updated_at"], usd["updated_at"]),
    }


def _gold_coin(symbol: str, allow_fetch: bool) -> Optional[Dict[str, Any]]:
    gram = _gram_gold(allow_fetch)
    if not gram:
        return None
    name, weight = GOLD_COINS[symbol]
    factor = weight * GOLD_PURITY_22K
    price = gram["price"] * factor
    return dict(gram, symbol=symbol, name=name, price=round(price, 2),
                change_amount=round(gram["change_amount"] * factor, 2),
                high_24h=round(price, 2), low_24h=round(price, 2))


# ================================================================ Genel arayüz
def get_quote(symbol: str, allow_fetch: bool = True) -> Optional[Dict[str, Any]]:
    """
    Bir sembolün güncel fiyatını döndürür (bulunamazsa None).
    Önce bellekteki son gerçek fiyata bakılır; yoksa ve izin varsa kaynaktan bir kez çekilir.
    """
    sym = normalize_symbol(symbol)
    if not sym:
        return None
    if sym == GRAM_GOLD:
        return _gram_gold(allow_fetch)
    if sym in GOLD_COINS:
        return _gold_coin(sym, allow_fetch)

    with _LOCK:
        cached = _PRICES.get(sym)
    if cached:
        return _view(cached)

    if not MARKET_OFFLINE and allow_fetch and time.time() - _NOT_FOUND.get(sym, 0) > 60:
        live = fetch_live(sym)
        if live is None and _looks_like_bist(sym):
            # "THYAO" gibi uzantısız yazılan kodlar Borsa İstanbul'da da aranır
            live = fetch_live(f"{sym}.IS")
            if live:
                sym = live["symbol"]
        if live is None and _looks_like_fund_code(sym):
            # "AFT" gibi 3 harfli kodlar TEFAS fonu olarak da aranır
            fund = f"{sym}{FUND_SUFFIX}"
            with _LOCK:
                cached = _PRICES.get(fund)
            if cached:
                return _view(cached)
            live = fetch_tefas(fund)
            if live:
                sym = live["symbol"]
        if live:
            _store([live])
            if sym not in TICKER_SYMBOLS:
                _ON_DEMAND.add(sym)
            with _LOCK:
                return _view(_PRICES[sym])
        _NOT_FOUND[sym] = time.time()

    ref = _reference_quote(sym)
    if ref is None and _looks_like_bist(sym):
        bist = f"{sym}.IS"
        with _LOCK:
            cached = _PRICES.get(bist)
        return _view(cached) if cached else _reference_quote(bist)
    return ref


def search(query: str, limit: int = 8) -> List[Dict[str, Any]]:
    """
    Yazarken öneri listesi: piyasa ekranındaki enstrümanlar ve bilinen Türkçe adlar içinde arar
    (dış servise gitmez). Tam bir sembol yazıldıysa onu da (bulunursa) başa ekler.
    """
    q = _fold(query)
    if not q:
        return []
    names = {sym: _fold(REFERENCE_PRICES[sym][0]) if sym in REFERENCE_PRICES else "" for sym in TICKER_SYMBOLS}
    names[GRAM_GOLD] = "gramaltin"
    names.update({sym: _fold(GOLD_COINS[sym][0]) for sym in GOLD_COINS})
    names.update({sym: _fold(KNOWN_FUNDS[sym]) for sym in KNOWN_FUNDS})
    alias_hits = {target for key, target in ALIASES.items() if key.startswith(q) or (len(q) >= 3 and q in key)}
    found: List[str] = []
    for sym in TICKER_SYMBOLS:
        if q in _fold(sym) or q in names.get(sym, "") or sym in alias_hits:
            found.append(sym)
    for sym in alias_hits:
        if sym not in found:
            found.append(sym)
    results = [q2 for q2 in (get_quote(sym, allow_fetch=False) for sym in found[:limit]) if q2]
    exact = normalize_symbol(query)
    if exact and all(r["symbol"] != exact for r in results):
        direct = get_quote(query, allow_fetch=True)
        if direct:
            results.insert(0, direct)
    return results[:limit]


def get_all_tickers() -> List[Dict[str, Any]]:
    """Piyasa ekranındaki enstrümanlar (bellekten, dış servise gitmeden)."""
    return [q for q in (get_quote(s, allow_fetch=False) for s in TICKER_SYMBOLS) if q]


def tracked_symbols() -> Set[str]:
    """Arka planda düzenli yenilenen semboller: piyasa listesi + kullanıcı varlıkları + sorgulananlar."""
    from backend.app import models
    from backend.app.database import SessionLocal

    symbols = {s for s in TICKER_SYMBOLS if s not in DERIVED_SYMBOLS} | set(FX_SYMBOLS.values()) | {"GC=F"}
    try:
        with SessionLocal() as db:
            symbols |= {row[0] for row in db.query(models.Asset.symbol).distinct().all()}
            symbols |= {row[0] for row in db.query(models.PriceAlert.symbol).filter(
                models.PriceAlert.is_active.is_(True), models.PriceAlert.triggered_at.is_(None)).distinct().all()}
    except Exception:
        pass
    symbols |= set(list(_ON_DEMAND)[:200])
    return symbols - DERIVED_SYMBOLS


def refresh_crypto() -> int:
    """Takip edilen tüm kripto fiyatlarını tek Binance isteğiyle yeniler."""
    symbols = sorted(s for s in tracked_symbols() if is_crypto(s))
    count = _store(fetch_binance(symbols))
    if count:
        STATUS["last_fast_refresh"] = _iso(time.time())
    return count


def refresh_others() -> int:
    """Döviz, emtia ve hisse fiyatlarını Yahoo Finance'ten (4 paralel bağlantıyla), fonları TEFAS'tan yeniler."""
    tracked = tracked_symbols()
    symbols = sorted(s for s in tracked if not is_crypto(s) and not is_fund(s))
    now = time.time()
    funds = sorted(s for s in tracked if is_fund(s) and now - _FUND_FETCHED.get(s, 0) >= FUND_REFRESH_SECONDS)
    with ThreadPoolExecutor(max_workers=4) as pool:
        quotes = [q for q in pool.map(fetch_yahoo, symbols) if q]
        quotes += [q for q in pool.map(fetch_tefas, funds) if q]
    count = _store(quotes)
    if count:
        STATUS["last_slow_refresh"] = _iso(time.time())
    return count


def market_status() -> Dict[str, Any]:
    with _LOCK:
        items = list(_PRICES.values())
    now = time.time()
    return {
        "mode": "offline-reference" if MARKET_OFFLINE else "live",
        "stored_symbols": len(items),
        "live_symbols": sum(1 for q in items
                            if q["source"] in LIVE_SOURCES and now - q["_ts"] <= MARKET_STALE_AFTER_SECONDS),
        "last_crypto_refresh": STATUS["last_fast_refresh"],
        "last_other_refresh": STATUS["last_slow_refresh"],
        "sources": {
            "BINANCE": "up" if _source_available("BINANCE") else "down",
            "YAHOO_FINANCE": "up" if _source_available("YAHOO") else "down",
            "TEFAS": "up" if _source_available("TEFAS") else "down",
        },
    }


def get_rate_to_base(currency: str) -> float:
    """1 birim 'currency' kaç TRY eder?"""
    cur = (currency or BASE_CURRENCY).upper()
    if cur == BASE_CURRENCY:
        return 1.0
    fx_symbol = FX_SYMBOLS.get(cur)
    quote = get_quote(fx_symbol) if fx_symbol else None
    if not quote:
        raise ValueError(f"Desteklenmeyen para birimi: {cur}")
    return float(quote["price"])


def convert(amount: float, from_currency: str, to_currency: str) -> float:
    """Tutarı bir para biriminden diğerine çevirir (TRY üzerinden çapraz kur)."""
    if from_currency.upper() == to_currency.upper():
        return amount
    return amount * get_rate_to_base(from_currency) / get_rate_to_base(to_currency)


def to_base(amount: float, currency: str) -> float:
    return amount * get_rate_to_base(currency)


def reset_state_for_tests() -> None:
    with _LOCK:
        _PRICES.clear()
    _ON_DEMAND.clear()
    _NOT_FOUND.clear()
    _FUND_FETCHED.clear()
    _SOURCE_DOWN_UNTIL.clear()
    STATUS.update(last_fast_refresh=None, last_slow_refresh=None)
