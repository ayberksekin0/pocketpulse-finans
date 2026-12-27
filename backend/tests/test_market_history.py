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
    # TEFAS: bu testlerde fon yok (fon testleri kendi sahte cevabını kurar)
    monkeypatch.setattr(market.requests, "post", lambda *a, **k: FakeResponse(200, {"resultList": []}))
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


# ---------------------------------------------------------------- Çeyrek/yarım/tam altın ve TEFAS fonları
def _tefas_rows(code, n=6):
    from datetime import date, timedelta
    base = {"TZL": 0.1400, "ZBJ": 2.5000}[code]
    return [{"tarih": (date.today() - timedelta(days=n - 1 - i)).isoformat(), "fonKodu": code,
             "fonUnvan": "ZİRAAT PORTFÖY TEST FONU", "fiyat": round(base * (1 + 0.001 * i), 6)} for i in range(n)]


@pytest.fixture()
def fake_tefas(monkeypatch, fake_sources):
    calls = []

    def fake_post(url, json=None, headers=None, timeout=None):
        calls.append((url, json))
        assert url == market.TEFAS_URL
        assert json["periyod"] in (1, 3, 6, 12, 36, 60)
        code = json["fonKodu"]
        if code not in ("TZL", "ZBJ"):
            return FakeResponse(200, {"resultList": []})
        return FakeResponse(200, {"resultList": list(reversed(_tefas_rows(code)))})  # sıralı gelmese de olur

    monkeypatch.setattr(market.requests, "post", fake_post)
    yield calls


def test_gold_coins_are_derived_from_gram_gold(client, fake_sources):
    gram = client.get("/api/market/quote", params={"symbol": "GRAMALTIN"}).json()["price"]
    for name, sym, grams in (("çeyrek", "CEYREKALTIN", 1.754), ("yarım altın", "YARIMALTIN", 3.508), ("tam", "TAMALTIN", 7.016)):
        body = client.get("/api/market/quote", params={"symbol": name}).json()
        assert body["symbol"] == sym and body["currency"] == "TRY"
        assert body["price"] == pytest.approx(gram * grams * 0.916, rel=1e-3)


def test_gold_coin_history_scales_gram_series(client, fake_sources):
    gram = client.get("/api/market/history", params={"symbol": "GRAMALTIN", "range": "1y"}).json()
    coin = client.get("/api/market/history", params={"symbol": "CEYREKALTIN", "range": "1y"}).json()
    assert coin["first"] == pytest.approx(gram["first"] * 1.754 * 0.916, rel=1e-3)


def test_fund_quote_from_tefas(client, fake_tefas):
    body = client.get("/api/market/quote", params={"symbol": "TZL"}).json()
    assert body["symbol"] == "TZL.FON" and body["asset_type"] == "FUND" and body["currency"] == "TRY"
    assert body["price"] == pytest.approx(0.1400 * 1.005, rel=1e-6)
    assert body["change_24h"] == pytest.approx(0.0995, abs=0.001)
    assert body["source"] == "TEFAS" and body["price_date"]
    basak = client.get("/api/market/quote", params={"symbol": "başak"}).json()
    assert basak["symbol"] == "ZBJ.FON"


def test_unknown_fund_code_is_404(client, fake_tefas):
    assert client.get("/api/market/quote", params={"symbol": "QQQ.FON"}).status_code == 404


def test_fund_history_and_what_if(client, fake_tefas):
    hist = client.get("/api/market/history", params={"symbol": "ZBJ", "range": "1m"}).json()
    assert hist["symbol"] == "ZBJ.FON" and len(hist["points"]) >= 6
    res = client.get("/api/market/what-if", params={"symbol": "ZBJ", "amount": 10000, "range": "1m"})
    assert res.status_code == 200, res.text
    assert res.json()["value"] == pytest.approx(10000 * 1.005, rel=1e-3)


def test_buy_fund_and_coin_as_investments(client, user, fake_tefas):
    pf = client.post("/api/portfolios", json={"name": "Fon ve altın"}, headers=user.headers).json()
    fund = client.post("/api/assets", json={"portfolio_id": pf["id"], "symbol": "tzl", "quantity": 100000,
                                            "unit_price": 0.14}, headers=user.headers)
    assert fund.status_code == 201, fund.text
    asset = fund.json()["asset"]
    assert asset["symbol"] == "TZL.FON" and asset["asset_type"] == "FUND"
    coin = client.post("/api/assets", json={"portfolio_id": pf["id"], "symbol": "çeyrek altın", "quantity": 2},
                       headers=user.headers)
    assert coin.status_code == 201, coin.text
    assert coin.json()["asset"]["symbol"] == "CEYREKALTIN"
    summary = client.get(f"/api/portfolios/{pf['id']}", headers=user.headers)
    assert summary.status_code == 200, summary.text


def test_search_finds_coins_and_funds(client, fake_tefas):
    syms = [q["symbol"] for q in client.get("/api/market/search", params={"q": "çeyrek"}).json()]
    assert "CEYREKALTIN" in syms
    syms = [q["symbol"] for q in client.get("/api/market/search", params={"q": "başak"}).json()]
    assert "ZBJ.FON" in syms


# ---------------------------------------------------------------- Adet yerine TL tutarıyla alım / satım
def test_buy_with_try_amount_fund_whole_units(client, user, fake_tefas):
    pf = client.post("/api/portfolios", json={"name": "TL ile"}, headers=user.headers).json()
    price = client.get("/api/market/quote", params={"symbol": "ZBJ"}).json()["price"]
    res = client.post("/api/assets", json={"portfolio_id": pf["id"], "symbol": "ZBJ", "amount_try": 10000},
                      headers=user.headers)
    assert res.status_code == 201, res.text
    body = res.json()
    import math
    assert body["asset"]["quantity"] == math.floor(10000 / price)
    assert body["transaction"]["amount"] <= 10000 and "10.000,00 TL için" in body["detail"]


def test_buy_with_try_amount_usd_crypto_uses_rate(client, user, fake_sources):
    pf = client.post("/api/portfolios", json={"name": "Kripto TL"}, headers=user.headers).json()
    btc = client.get("/api/market/quote", params={"symbol": "BTC"}).json()["price"]
    usd = client.get("/api/market/quote", params={"symbol": "USDTRY=X"}).json()["price"]
    res = client.post("/api/assets", json={"portfolio_id": pf["id"], "symbol": "BTC", "amount_try": 50000},
                      headers=user.headers)
    assert res.status_code == 201, res.text
    assert res.json()["asset"]["quantity"] == pytest.approx(50000 / usd / btc, rel=1e-6)


def test_try_amount_rules(client, user, fake_tefas):
    pf = client.post("/api/portfolios", json={"name": "Kurallar"}, headers=user.headers).json()
    both = client.post("/api/assets", json={"portfolio_id": pf["id"], "symbol": "ZBJ", "quantity": 1, "amount_try": 10},
                       headers=user.headers)
    assert both.status_code == 422
    neither = client.post("/api/assets", json={"portfolio_id": pf["id"], "symbol": "ZBJ"}, headers=user.headers)
    assert neither.status_code == 422
    too_small = client.post("/api/assets", json={"portfolio_id": pf["id"], "symbol": "ZBJ", "amount_try": 1},
                            headers=user.headers)
    assert too_small.status_code == 400 and "1 adet bile" in too_small.json()["detail"]


def test_sell_with_try_amount(client, user, fake_tefas):
    pf = client.post("/api/portfolios", json={"name": "Satış"}, headers=user.headers).json()
    asset = client.post("/api/assets", json={"portfolio_id": pf["id"], "symbol": "ZBJ", "quantity": 4000},
                        headers=user.headers).json()["asset"]
    price = asset["current_price"]
    part = client.post(f"/api/assets/{asset['id']}/sell", json={"amount_try": 2500}, headers=user.headers)
    assert part.status_code == 200, part.text
    import math
    sold = math.floor(2500 / price)
    assert part.json()["remaining_quantity"] == 4000 - sold
    too_much = client.post(f"/api/assets/{asset['id']}/sell", json={"amount_try": 1_000_000}, headers=user.headers)
    assert too_much.status_code == 400 and "en fazla bu kadar" in too_much.json()["detail"]
    rest_value = (4000 - sold) * price
    all_ = client.post(f"/api/assets/{asset['id']}/sell", json={"amount_try": round(rest_value, 2)}, headers=user.headers)
    assert all_.status_code == 200 and all_.json()["asset_closed"] is True
