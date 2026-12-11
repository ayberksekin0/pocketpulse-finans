"""
Piyasa Verisi Uç Noktaları  –  /api/market
Herkese açıktır (giriş gerektirmez); yalnızca okuma yapar.
"""
import bisect
from datetime import date as date_type, datetime, time as dtime, timedelta
from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, Query

from backend.app import schemas
from backend.app.enums import Currency
from backend.app.exceptions import BusinessRuleError, NotFoundError, ServiceUnavailableError
from backend.app.routers.docs import errors
from backend.app.services.common import money
from backend.app.services import history
from backend.app.services.market import (
    FX_SYMBOLS, convert, get_all_tickers, get_quote, market_status, search,
)

router = APIRouter(prefix="/api/market", tags=["Piyasa Verileri"])


@router.get("/tickers", response_model=List[schemas.MarketQuote], summary="Popüler enstrümanların canlı fiyatları")
def tickers():
    """
    Kripto (Binance), döviz, altın, emtia ve hisse (Yahoo Finance) fiyatları.
    Fiyatlar sunucu tarafında arka planda yenilenir (kripto 30 sn, diğerleri 90 sn);
    bu uç nokta dış servise gitmeden son fiyatları anında döndürür.
    """
    return get_all_tickers()


@router.get("/status", response_model=schemas.MarketStatus, summary="Canlı veri servisinin durumu")
def status():
    """Son yenileme zamanları ve veri kaynaklarına erişilebilirlik."""
    return market_status()


@router.get("/quote", response_model=schemas.MarketQuote, summary="Sembol fiyat sorgula",
            responses=errors(404, 422, 503))
def quote(symbol: str = Query(..., min_length=1, max_length=30,
                              description="Örn: BTC, AAPL, THYAO.IS, USDTRY=X, GC=F, GRAMALTIN")):
    """
    Sembol ya da Türkçe ad kabul eder ("dolar", "gram altın", "bitcoin", "thy", "apple").
    Borsa İstanbul kodları uzantısız da yazılabilir ("THYAO" → THYAO.IS).
    Bilinmeyen sembol için **404**, fiyat kaynağına ulaşılamıyorsa **503** döner.
    """
    result = get_quote(symbol)
    if result is None:
        status = market_status()
        if "down" in status["sources"].values():
            raise ServiceUnavailableError(
                "Fiyat kaynağına şu an ulaşılamıyor; bu sembol kontrol edilemedi. İnternet bağlantısını kontrol edip tekrar deneyin.")
        raise NotFoundError(f"'{symbol.upper()}' sembolü için piyasa verisi")
    return result


@router.get("/search", response_model=List[schemas.MarketQuote], summary="Sembol / isim ara (öneri listesi)")
def search_symbols(q: str = Query(..., min_length=1, max_length=40, description="Örn: dolar, altın, bitcoin, thy, apple")):
    """
    Yazarken öneri listesi için: Türkçe adlarla da arar ("dolar", "gram altın", "türk hava yolları").
    Eşleşme yoksa boş liste döner.
    """
    return search(q)


@router.get("/convert", response_model=schemas.CurrencyConversion, summary="Döviz çevirici",
            responses=errors(422))
def convert_currency(
    amount: float = Query(..., gt=0),
    from_currency: Currency = Query(Currency.USD),
    to_currency: Currency = Query(Currency.TRY),
):
    """Güncel kurlarla para birimi çevirir (TRY üzerinden çapraz kur)."""
    rate = convert(1.0, from_currency.value, to_currency.value)
    return schemas.CurrencyConversion(
        amount=amount, from_currency=from_currency, to_currency=to_currency,
        rate=round(rate, 6), result=money(amount * rate),
    )


Range = Literal["1d", "1w", "1m", "1y"]
RANGE_DOC = "1d = son 1 gün, 1w = 1 hafta, 1m = 1 ay, 1y = 1 yıl"


def _series_or_error(symbol: str, rng: str):
    quote = get_quote(symbol)
    if quote is None:
        raise NotFoundError(f"'{symbol.upper()}' sembolü için piyasa verisi")
    sym = quote["symbol"]
    points = history.get_series(sym, rng)
    if not points:
        raise ServiceUnavailableError(
            "Geçmiş fiyat verisine şu an ulaşılamıyor. İnternet bağlantısını kontrol edip tekrar deneyin.")
    return quote, sym, history.with_live_tail(sym, points)


@router.get("/history", response_model=schemas.MarketHistory, summary="Geçmiş fiyatlar (grafik için)",
            responses=errors(404, 422, 503))
def price_history(
    symbol: str = Query(..., min_length=1, max_length=30, description="Örn: BTC, AAPL, THYAO.IS, GRAMALTIN"),
    range: Range = Query("1d", description=RANGE_DOC),  # noqa: A002
):
    """
    Seçilen aralıktaki gerçek fiyat serisi (Binance / Yahoo Finance). Sonuçlar önbelleklenir,
    son nokta her zaman anlık fiyattır. Kaynağa ulaşılamazsa **503** döner.
    """
    quote, sym, pts = _series_or_error(symbol, range)
    prices = [p for _, p in pts]
    first, last = prices[0], prices[-1]
    return schemas.MarketHistory(
        symbol=sym, name=quote["name"], asset_type=quote["asset_type"], currency=quote["currency"], range=range,
        points=[schemas.HistoryPoint(t=t, p=p) for t, p in pts],
        first=first, last=last, high=max(prices), low=min(prices),
        change_amount=round(last - first, 6),
        change_percent=round((last - first) / first * 100.0, 2) if first else 0.0,
    )


@router.get("/sparklines", response_model=Dict[str, List[float]], summary="Mini grafikler (son 1 gün)")
def sparklines():
    """
    Piyasa ekranındaki tüm sembollerin son 1 günlük fiyat seyri (en fazla 48 nokta).
    Arka planda 10 dakikada bir yenilenir; bu uç nokta dış servise gitmez.
    """
    return history.sparklines()


def _point_on_or_before(points, t_ms):
    """t anına kadar (dahil) olan son nokta; yoksa None."""
    times = [t for t, _ in points]
    i = bisect.bisect_right(times, t_ms) - 1
    return points[i] if i >= 0 else None


def _resolve_start(sym: str, day: date_type):
    """
    Seçilen günün kapanış fiyatı: o günün sonuna kadar olan son fiyat noktası.
    Hafta sonu / tatil seçilirse bir önceki işlem gününün fiyatı kullanılır.
    Tarihi kapsayan en kısa (en ayrıntılı) seri seçilir: 1 hafta → 1 ay → 1 yıl → 2 yıl.
    """
    day_end_ms = int(datetime.combine(day + timedelta(days=1), dtime()).timestamp() * 1000) - 1
    earliest = None
    for rng in ("1w", "1m", "1y", "2y"):
        points = history.get_series(sym, rng)
        if not points:
            continue
        earliest = points[0][0] if earliest is None else min(earliest, points[0][0])
        if points[0][0] <= day_end_ms:
            point = _point_on_or_before(points, day_end_ms)
            if point:
                return rng, point
    if earliest is None:
        raise ServiceUnavailableError(
            "Geçmiş fiyat verisine şu an ulaşılamıyor. İnternet bağlantısını kontrol edip tekrar deneyin.")
    first_day = datetime.fromtimestamp(earliest / 1000).date()
    raise BusinessRuleError(
        f"Bu varlık için {day.strftime('%d.%m.%Y')} tarihinde fiyat verisi yok. "
        f"En erken {first_day.strftime('%d.%m.%Y')} seçilebilir.")


def _fx_at(fx_symbol: Optional[str], rng: str, t_ms: int) -> float:
    """Alış anındaki döviz kuru; seri o anı kapsamıyorsa daha uzun seriye bakılır."""
    order = ["1w", "1m", "1y", "2y"]
    fallback = None
    for r in order[order.index(rng) if rng in order else 0:]:
        series = history.get_series(fx_symbol, r) if fx_symbol else None
        if not series:
            continue
        point = _point_on_or_before(series, t_ms)
        if point:
            return point[1]
        fallback = fallback or series[0][1]
    if fallback is None:
        raise ServiceUnavailableError("Geçmiş döviz kuru verisine şu an ulaşılamıyor.")
    return fallback


@router.get("/what-if", response_model=schemas.WhatIfResult, summary="Ne olurdu? (geçmişte alsaydım)",
            responses=errors(400, 404, 422, 503))
def what_if(
    symbol: str = Query(..., min_length=1, max_length=30),
    amount: float = Query(10000, gt=0, le=1_000_000_000, description="Yatırılacak tutar (TL)"),
    range: Range = Query("1y", description=RANGE_DOC),  # noqa: A002
    date: Optional[date_type] = Query(  # noqa: A002
        None, description="Alış tarihi (YYYY-MM-DD). Verilirse `range` yerine kullanılır; en fazla 2 yıl öncesi."),
):
    """
    "X TL ile o gün bu varlığı alsaydım bugün kaç TL ederdi, ne kadar kazanırdım?"

    * `range` ile: 1 hafta / 1 ay / 1 yıl önceki fiyattan hesaplanır.
    * `date` ile: seçilen günün kapanış fiyatından hesaplanır (hafta sonu / tatilse önceki işlem günü).
      Bugün ya da gelecek bir tarih ve 2 yıldan eski bir tarih **400** döner.

    Dolar bazlı varlıklarda o günkü ve bugünkü dolar kuru ayrı ayrı kullanılır (kur farkı da hesaba katılır).
    """
    if date is not None:
        today = date_type.today()
        if date >= today:
            raise BusinessRuleError("Bugünden önceki bir tarih seçin.")
        if (today - date).days > history.MAX_LOOKBACK_DAYS:
            raise BusinessRuleError("En fazla 2 yıl öncesine kadar bir tarih seçebilirsiniz.")
        quote = get_quote(symbol)
        if quote is None:
            raise NotFoundError(f"'{symbol.upper()}' sembolü için piyasa verisi")
        sym = quote["symbol"]
        used_range, (start_t, start_price) = _resolve_start(sym, date)
        end_price = float(quote["price"])
    else:
        quote, sym, pts = _series_or_error(symbol, range)
        used_range = range
        start_t, start_price = pts[0]
        end_price = pts[-1][1]
    currency = quote["currency"].upper()
    fx_start = fx_end = 1.0
    if currency != "TRY":
        fx_start = _fx_at(FX_SYMBOLS.get(currency), used_range, start_t)
        fx_end = convert(1.0, currency, "TRY")
    units = amount / fx_start / start_price
    value = units * end_price * fx_end
    return schemas.WhatIfResult(
        symbol=sym, name=quote["name"], asset_type=quote["asset_type"], currency=currency, range=used_range,
        requested_date=date, amount=money(amount), start_time=start_t, start_price=start_price, end_price=end_price,
        units=round(units, 8), value=money(value), pnl=money(value - amount),
        pnl_percent=round((value - amount) / amount * 100.0, 2),
    )
