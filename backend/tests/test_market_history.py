"""
Geçmiş fiyat, mini grafik ve "Ne olurdu?" testleri.
Gerçek internet kullanılmaz: Binance klines ve Yahoo chart yanıtları sahte verilerle taklit edilir.
"""
import json
import time

import pytest

from backend.app.services import history, market

DAY_MS = 86_400_000
NOW_MS = int(time.time() * 1000)

# sembol → (yıl başındaki fiyat, bugünkü fiyat, para birimi)
SERIES = {
    "BTCUSDT": (50_000.0, 100_000.0, "USD"),
    "THYAO.IS": (160.0, 320.0, "TRY"),
    "AAPL": (100.0, 230.0, "USD"),
    "USDTRY=X": (20.0, 42.5, "TRY"),
    "GC=F": (2000.0, 2700.0, "USD"),
}


class FakeResponse:
    def __init__(self, status_code, payload):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


def _line(first, last, n=5):
    return [first + (last - first) * i / (n - 1) for i in range(n)]


@pytest.fixture
def fake_sources(monkeypatch):
    calls = []

    def fake_get(url, params=None, headers=None, timeout=None):
        calls.append(url)
        params = params or {}
        if "binance" in url:
            if url.endswith("/klines"):
                if params["symbol"] not in SERIES:
                    return FakeResponse(400, {"code": -1121, "msg": "Invalid symbol."})
                first, last, _ = SERIES[params["symbol"]]
                prices = _line(first, last)
                start = NOW_MS - 4 * DAY_MS
                return FakeResponse(200, [[start + i * DAY_MS, "0", "0", "0", str(p)] for i, p in enumerate(prices)])
            syms = json.loads(params["symbols"]) if "symbols" in params else [params["symbol"]]
            rows = [{"symbol": s, "lastPrice": str(SERIES[s][1]), "priceChangePercent": "1"} for s in syms if s in SERIES]
            return FakeResponse(200, rows if "symbols" in params else rows[0])
        if "yahoo" in url:
            symbol = url.rsplit("/", 1)[-1]
            if symbol not in SERIES:
                return FakeResponse(404, {"chart": {"result": None}})
            first, last, cur = SERIES[symbol]
            prices = _line(first, last)
            start = NOW_MS // 1000 - 4 * 86_400
            return FakeResponse(200, {"chart": {"result": [{
                "meta": {"regularMarketPrice": last, "chartPreviousClose": last, "currency": cur},
                "timestamp": [start + i * 86_400 for i in range(len(prices))],
                "indicators": {"quote": [{"close": prices}]},
            }]}})
        raise AssertionError(url)

    monkeypatch.setattr(market, "MARKET_OFFLINE", False)
    monkeypatch.setattr(history, "MARKET_OFFLINE", False)
    monkeypatch.setattr(market.requests, "get", fake_get)
    market.reset_state_for_tests()
    history.reset_state_for_tests()
    yield calls
    market.reset_state_for_tests()
    history.reset_state_for_tests()


def test_history_crypto_uses_klines_and_ends_with_live_price(client, fake_sources):
    res = client.get("/api/market/history", params={"symbol": "BTC", "range": "1y"})
    assert res.status_code == 200
    body = res.json()
    assert body["symbol"] == "BTCUSDT" and body["currency"] == "USD"
    assert body["first"] == 50_000.0 and body["last"] == 100_000.0
    assert body["change_percent"] == 100.0
    assert body["points"][-1]["p"] == 100_000.0
    assert any(c.endswith("/klines") for c in fake_sources)


def test_history_is_cached(client, fake_sources):
    client.get("/api/market/history", params={"symbol": "THYAO.IS", "range": "1m"})
    before = len(fake_sources)
    client.get("/api/market/history", params={"symbol": "THYAO.IS", "range": "1m"})
    assert len(fake_sources) == before, "ikinci istek önbellekten gelmeli"


def test_gram_gold_history_combines_ounce_and_usdtry(client, fake_sources):
    res = client.get("/api/market/history", params={"symbol": "GRAMALTIN", "range": "1y"})
    assert res.status_code == 200
    first = res.json()["points"][0]["p"]
    assert first == pytest.approx(2000.0 * 20.0 / market.TROY_OUNCE_GRAMS, abs=0.01)


def test_what_if_try_asset(client, fake_sources):
    res = client.get("/api/market/what-if", params={"symbol": "THYAO.IS", "amount": 10000, "range": "1y"})
    assert res.status_code == 200
    body = res.json()
    assert body["value"] == pytest.approx(20000.0) and body["pnl_percent"] == 100.0


def test_what_if_usd_asset_includes_exchange_rate_change(client, fake_sources):
    # 10.000 TL → o gün 500 $ (kur 20) → 5 hisse (100 $) → bugün 5 × 230 $ × 42,5 TL
    res = client.get("/api/market/what-if", params={"symbol": "AAPL", "amount": 10000, "range": "1y"})
    assert res.status_code == 200
    body = res.json()
    assert body["units"] == pytest.approx(5.0)
    assert body["value"] == pytest.approx(5 * 230 * 42.5, rel=1e-4)


def _days_ago(n):
    from datetime import date, timedelta
    return (date.today() - timedelta(days=n)).isoformat()


def test_what_if_with_chosen_date_uses_that_days_close(client, fake_sources):
    # Sahte seri: 4 gün önce 160 → bugün 320, günde +40. 2 gün önceki kapanış 240.
    res = client.get("/api/market/what-if", params={"symbol": "THYAO", "amount": 12000, "date": _days_ago(2)})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["start_price"] == pytest.approx(240.0)
    assert body["requested_date"] == _days_ago(2)
    assert body["value"] == pytest.approx(16000.0) and body["pnl"] == pytest.approx(4000.0)


def test_what_if_with_date_usd_asset_uses_that_days_exchange_rate(client, fake_sources):
    res = client.get("/api/market/what-if", params={"symbol": "AAPL", "amount": 10000, "date": _days_ago(2)})
    assert res.status_code == 200, res.text
    body = res.json()
    # 2 gün önce: AAPL 165 $, kur 31,25 TL; bugün 230 $, kur 42,5 TL
    assert body["units"] == pytest.approx(10000 / 31.25 / 165, rel=1e-6)
    assert body["value"] == pytest.approx(10000 / 31.25 / 165 * 230 * 42.5, rel=1e-4)


def test_what_if_date_rules(client, fake_sources):
    today = client.get("/api/market/what-if", params={"symbol": "BTC", "date": _days_ago(0)})
    assert today.status_code == 400 and "Bugünden önceki" in today.json()["detail"]
    future = client.get("/api/market/what-if", params={"symbol": "BTC", "date": _days_ago(-3)})
    assert future.status_code == 400
    too_old = client.get("/api/market/what-if", params={"symbol": "BTC", "date": _days_ago(800)})
    assert too_old.status_code == 400 and "2 yıl" in too_old.json()["detail"]
    # Sahte seride yalnızca son 4 günün verisi var: 10 gün öncesi için anlaşılır bir 400
    no_data = client.get("/api/market/what-if", params={"symbol": "BTC", "date": _days_ago(10)})
    assert no_data.status_code == 400 and "En erken" in no_data.json()["detail"]
    bad = client.get("/api/market/what-if", params={"symbol": "BTC", "date": "31-12-2025"})
    assert bad.status_code == 422


def test_sparklines_refresh(client, fake_sources):
    assert history.refresh_sparklines() >= 3
    data = client.get("/api/market/sparklines").json()
    assert data["BTCUSDT"][0] == 50_000.0 and len(data["BTCUSDT"]) <= history.SPARK_POINTS


def test_history_without_internet_returns_503(client):
    # Testler varsayılan olarak çevrimdışı modda: uydurma veri üretilmez, 503 döner
    history.reset_state_for_tests()
    res = client.get("/api/market/history", params={"symbol": "BTC", "range": "1d"})
    assert res.status_code == 503
    assert res.json()["error"] == "SERVICE_UNAVAILABLE"


def test_history_unknown_symbol_and_bad_range(client):
    assert client.get("/api/market/history", params={"symbol": "YOKBOYLE1", "range": "1d"}).status_code == 404
    assert client.get("/api/market/history", params={"symbol": "BTC", "range": "5y"}).status_code == 422


def test_turkish_names_and_search(client):
    # Türkçe adlar ve uzantısız BIST kodları da tanınır
    for text, symbol in [("Dolar", "USDTRY=X"), ("gram altın", "GRAMALTIN"), ("Bitcoin", "BTCUSDT"),
                         ("thyao", "THYAO.IS"), ("THY", "THYAO.IS"), ("apple", "AAPL"), ("gümüş", "SI=F")]:
        res = client.get("/api/market/quote", params={"symbol": text})
        assert res.status_code == 200 and res.json()["symbol"] == symbol, text
    found = [q["symbol"] for q in client.get("/api/market/search", params={"q": "türk hava"}).json()]
    assert "THYAO.IS" in found
    assert client.get("/api/market/search", params={"q": "zzzqqq"}).json() == []


def test_alert_with_turkish_name_stores_real_symbol(client, user):
    gram = client.get("/api/market/quote", params={"symbol": "GRAMALTIN"}).json()["price"]
    res = client.post("/api/alerts", json={"symbol": "altın", "condition": "BELOW", "target_price": round(gram - 50, 2)},
                      headers=user.headers)
    assert res.status_code == 201 and res.json()["symbol"] == "GRAMALTIN"
