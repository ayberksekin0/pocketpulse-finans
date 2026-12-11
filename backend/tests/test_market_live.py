"""
Canlı piyasa servisi testleri.
Gerçek internet kullanılmaz: Binance ve Yahoo Finance yanıtları, gerçek API'lerin
JSON formatında sahte (mock) yanıtlarla taklit edilir.
"""
import time

import pytest
import requests

from backend.app import models
from backend.app.database import SessionLocal
from backend.app.services import market


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


def _binance_row(symbol, price, change_pct):
    return {"symbol": symbol, "lastPrice": str(price), "priceChangePercent": str(change_pct),
            "priceChange": str(price * change_pct / 100), "highPrice": str(price * 1.02),
            "lowPrice": str(price * 0.98)}


def _yahoo_payload(price, prev_close, currency="TRY", name=None):
    return {"chart": {"result": [{
        "meta": {"regularMarketPrice": price, "chartPreviousClose": prev_close * 0.9, "currency": currency,
                 "regularMarketDayHigh": price * 1.01, "regularMarketDayLow": price * 0.99,
                 "longName": name, "instrumentType": "EQUITY"},
        "indicators": {"quote": [{"close": [prev_close * 0.95, prev_close, price]}]},
    }], "error": None}}


YAHOO_DATA = {
    "USDTRY=X": (42.50, 42.00, "TRY"), "EURTRY=X": (49.10, 49.00, "TRY"), "GBPTRY=X": (56.0, 56.0, "TRY"),
    "EURUSD=X": (1.15, 1.15, "USD"), "GC=F": (2700.0, 2650.0, "USD"), "SI=F": (32.0, 32.0, "USD"),
    "CL=F": (70.0, 71.0, "USD"), "AAPL": (230.0, 225.0, "USD"), "MSFT": (430.0, 430.0, "USD"),
    "NVDA": (140.0, 139.0, "USD"), "TSLA": (250.0, 250.0, "USD"), "THYAO.IS": (320.0, 310.0, "TRY"),
    "ASELS.IS": (66.0, 65.0, "TRY"), "EREGL.IS": (49.0, 49.0, "TRY"),
}


@pytest.fixture
def live_market(monkeypatch):
    """Piyasa servisini 'canlı' moda alır ve dış istekleri sahte yanıtlarla karşılar."""
    calls = []

    def fake_get(url, params=None, headers=None, timeout=None):
        calls.append((url, params))
        if "binance" in url:
            if "symbols" in (params or {}):
                import json
                syms = json.loads(params["symbols"])
                if "YOKUSDT" in syms:
                    return FakeResponse(400, {"code": -1121, "msg": "Invalid symbol."})
                return FakeResponse(200, [_binance_row(s, 100000.0 if s == "BTCUSDT" else 1000.0, 2.5) for s in syms])
            sym = params["symbol"]
            if sym == "YOKUSDT":
                return FakeResponse(400, {"code": -1121, "msg": "Invalid symbol."})
            return FakeResponse(200, _binance_row(sym, 5.0, -1.0))
        if "yahoo" in url:
            symbol = url.rsplit("/", 1)[-1]
            if symbol not in YAHOO_DATA and symbol != "GOOGL":
                return FakeResponse(404, {"chart": {"result": None}})
            price, prev, cur = YAHOO_DATA.get(symbol, (170.0, 168.0, "USD"))
            return FakeResponse(200, _yahoo_payload(price, prev, cur, name="Alphabet Inc." if symbol == "GOOGL" else None))
        raise AssertionError(url)

    monkeypatch.setattr(market, "MARKET_OFFLINE", False)
    monkeypatch.setattr(market.requests, "get", fake_get)
    market.reset_state_for_tests()
    yield calls
    market.reset_state_for_tests()


def test_crypto_refresh_uses_single_batch_request_and_persists(live_market):
    count = market.refresh_crypto()
    assert count >= 5
    binance_calls = [c for c in live_market if "binance" in c[0]]
    assert len(binance_calls) == 1, "tüm kriptolar tek istekte çekilmeli"

    btc = market.get_quote("BTC")
    assert btc["price"] == 100000.0 and btc["source"] == "BINANCE" and btc["is_live"] is True
    with SessionLocal() as db:
        row = db.get(models.MarketPrice, "BTCUSDT")
        assert row is not None and row.price == 100000.0


def test_yahoo_refresh_and_daily_change(live_market):
    assert market.refresh_others() >= 10
    thy = market.get_quote("THYAO.IS")
    # değişim, bir önceki günün kapanışına göre: (320 - 310) / 310
    assert thy["price"] == 320.0 and thy["change_24h"] == pytest.approx(3.23, abs=0.01)
    assert thy["currency"] == "TRY" and thy["source"] == "YAHOO_FINANCE"


def test_gram_gold_is_derived_from_ounce_and_usdtry(live_market):
    market.refresh_others()
    gram = market.get_quote("gram altın")
    assert gram["symbol"] == "GRAMALTIN" and gram["source"] == "DERIVED"
    assert gram["price"] == pytest.approx(2700.0 * 42.50 / 31.1034768, abs=0.01)


def test_prices_survive_restart_via_database(live_market):
    market.refresh_crypto()
    market.reset_state_for_tests()  # sunucu yeniden başladı gibi bellek boşaltılır
    assert market.load_from_database() >= 5
    btc = market.get_quote("BTCUSDT", allow_fetch=False)
    assert btc["price"] == 100000.0 and btc["source"] == "BINANCE"


def test_stale_price_is_marked_not_live(live_market):
    market.refresh_crypto()
    with market._LOCK:
        market._PRICES["BTCUSDT"]["_ts"] = time.time() - 3600
    btc = market.get_quote("BTCUSDT")
    assert btc["price"] == 100000.0 and btc["is_live"] is False


def test_unknown_symbol_on_demand_and_404(live_market, client):
    res = client.get("/api/market/quote", params={"symbol": "GOOGL"})
    assert res.status_code == 200 and res.json()["name"] == "Alphabet Inc."
    assert "GOOGL" in market.tracked_symbols()  # artık düzenli yenilenir
    assert client.get("/api/market/quote", params={"symbol": "BOYLEBIRSEYYOK"}).status_code == 404


def test_invalid_symbol_in_batch_falls_back_to_single_requests(live_market):
    rows = market.fetch_binance(["BTCUSDT", "YOKUSDT"])
    assert [r["symbol"] for r in rows] == ["BTCUSDT"]


def test_network_down_trips_circuit_breaker(monkeypatch):
    calls = []

    def boom(*args, **kwargs):
        calls.append(1)
        raise requests.exceptions.ConnectionError("internet yok")

    monkeypatch.setattr(market, "MARKET_OFFLINE", False)
    monkeypatch.setattr(market.requests, "get", boom)
    market.reset_state_for_tests()
    assert market.fetch_binance(["BTCUSDT"]) == []
    first = len(calls)
    assert market.fetch_binance(["BTCUSDT"]) == []
    assert len(calls) == first, "kaynak kapalıyken tekrar istek atılmamalı"
    # Yine de referans/son fiyatla yanıt verilir, API çökmez
    assert market.get_quote("BTCUSDT")["source"] == "OFFLINE_REFERENCE"
    market.reset_state_for_tests()


def test_market_status_endpoint(client):
    res = client.get("/api/market/status")
    assert res.status_code == 200 and "sources" in res.json()


def test_login_rate_limit(client, user):
    for _ in range(8):
        assert client.post("/api/auth/login", json={"email": user.email, "password": "yanlis"}).status_code == 401
    res = client.post("/api/auth/login", json={"email": user.email, "password": user.password})
    assert res.status_code == 429 and res.json()["error"] == "TOO_MANY_REQUESTS"


def test_admin_backup(client, admin_headers, user):
    from backend.app.database import IS_SQLITE
    res = client.post("/api/admin/backups", headers=admin_headers)
    if not IS_SQLITE:  # PostgreSQL'de yedeklemeyi veritabanı sağlayıcısı yapar
        assert res.status_code == 400 and "SQLite" in res.json()["detail"]
        return
    assert res.status_code == 201 and res.json()["file"].startswith("pocketpulse-")
    assert client.get("/api/admin/backups", headers=admin_headers).json()[0]["file"] == res.json()["file"]
    assert client.post("/api/admin/backups", headers=user.headers).status_code == 403
