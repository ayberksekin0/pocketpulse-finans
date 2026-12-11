"""Yatırım, piyasa, rapor ve dashboard testleri (piyasa servisi çevrimdışı referans fiyatlarla çalışır)."""
import pytest


def _portfolio_id(client, user):
    return client.get("/api/portfolios", headers=user.headers).json()[0]["id"]


def test_market_endpoints(client):
    res = client.get("/api/market/quote", params={"symbol": "btc"})
    assert res.status_code == 200 and res.json()["symbol"] == "BTCUSDT"
    assert client.get("/api/market/quote", params={"symbol": "OLMAYANSEMBOL"}).status_code == 404
    assert len(client.get("/api/market/tickers").json()) >= 10
    res = client.get("/api/market/convert", params={"amount": 100, "from_currency": "USD", "to_currency": "TRY"})
    assert res.status_code == 200 and res.json()["result"] > 100


def test_buy_weighted_average_and_sell(client, user):
    pid = _portfolio_id(client, user)

    assert client.post("/api/assets", json={"portfolio_id": pid, "symbol": "YOKBOYLE", "quantity": 1},
                       headers=user.headers).status_code == 404

    res = client.post("/api/assets", json={"portfolio_id": pid, "symbol": "THYAO.IS", "quantity": 10,
                                           "unit_price": 300}, headers=user.headers)
    assert res.status_code == 201
    asset = res.json()["asset"]
    assert asset["currency"] == "TRY" and asset["asset_type"] == "STOCK"
    assert res.json()["transaction"]["transaction_type"] == "BUY"

    # ağırlıklı ortalama: (10×300 + 10×330) / 20 = 315
    res = client.post("/api/assets", json={"portfolio_id": pid, "symbol": "thyao.is", "quantity": 10,
                                           "unit_price": 330}, headers=user.headers)
    asset = res.json()["asset"]
    assert asset["quantity"] == 20 and asset["average_buy_price"] == pytest.approx(315)

    assert client.post(f"/api/assets/{asset['id']}/sell", json={"quantity": 25},
                       headers=user.headers).status_code == 400

    res = client.post(f"/api/assets/{asset['id']}/sell", json={"quantity": 5, "unit_price": 335},
                      headers=user.headers)
    assert res.status_code == 200
    assert res.json()["realized_pnl"] == pytest.approx(100)  # (335 − 315) × 5
    assert res.json()["remaining_quantity"] == 15

    res = client.post(f"/api/assets/{asset['id']}/sell", json={"quantity": 15}, headers=user.headers)
    assert res.json()["asset_closed"] is True
    assert client.get(f"/api/assets/{asset['id']}", headers=user.headers).status_code == 404

    # yatırım kayıtları silinemez
    tx_id = res.json()["transaction"]["id"]
    assert client.delete(f"/api/transactions/{tx_id}", headers=user.headers).status_code == 400
    assert client.patch(f"/api/transactions/{tx_id}", json={"amount": 1}, headers=user.headers).status_code == 400


def test_buy_with_account_checks_currency_and_balance(client, user):
    pid = _portfolio_id(client, user)
    try_acc = user.create_account(name="TL", opening_balance=1000)
    usd_acc = user.create_account(name="USD", currency="USD", account_type="SAVINGS", opening_balance=500)

    res = client.post("/api/assets", json={"portfolio_id": pid, "symbol": "AAPL", "quantity": 1,
                                           "account_id": try_acc["id"]}, headers=user.headers)
    assert res.status_code == 400 and "USD" in res.json()["detail"]

    res = client.post("/api/assets", json={"portfolio_id": pid, "symbol": "AAPL", "quantity": 1,
                                           "unit_price": 200, "account_id": usd_acc["id"]}, headers=user.headers)
    assert res.status_code == 201 and user.balance(usd_acc["id"]) == 300

    res = client.post("/api/assets", json={"portfolio_id": pid, "symbol": "AAPL", "quantity": 10,
                                           "unit_price": 200, "account_id": usd_acc["id"]}, headers=user.headers)
    assert res.status_code == 400  # yetersiz bakiye

    asset_id = client.get("/api/assets", headers=user.headers).json()[0]["id"]
    client.post(f"/api/assets/{asset_id}/sell", json={"quantity": 1, "unit_price": 250, "account_id": usd_acc["id"]},
                headers=user.headers)
    assert user.balance(usd_acc["id"]) == 550


def test_portfolio_crud_and_rules(client, user):
    res = client.post("/api/portfolios", json={"name": "Kripto"}, headers=user.headers)
    assert res.status_code == 201
    pid = res.json()["id"]
    assert client.post("/api/portfolios", json={"name": "kripto"}, headers=user.headers).status_code == 409
    assert client.patch(f"/api/portfolios/{pid}", json={"description": "Uzun vade"},
                        headers=user.headers).status_code == 200
    assert client.put(f"/api/portfolios/{pid}", json={"name": "Kripto 2", "description": None},
                      headers=user.headers).json()["name"] == "Kripto 2"

    client.post("/api/assets", json={"portfolio_id": pid, "symbol": "ETH", "quantity": 1}, headers=user.headers)
    detail = client.get(f"/api/portfolios/{pid}", headers=user.headers).json()
    assert detail["asset_count"] == 1 and detail["total_value"] > 0 and detail["currency"] == "TRY"

    assert client.delete(f"/api/portfolios/{pid}", headers=user.headers).status_code == 409
    assert client.delete(f"/api/portfolios/{pid}?force=true", headers=user.headers).status_code == 204


def test_reports(client, demo_headers, user):
    monthly = client.get("/api/reports/monthly", headers=demo_headers).json()
    assert monthly["total_income"] > 0 and monthly["expense_by_category"]
    assert sum(i["percentage"] for i in monthly["expense_by_category"]) == pytest.approx(100, abs=0.1)

    trend = client.get("/api/reports/trend", params={"months": 3}, headers=demo_headers).json()
    assert len(trend["points"]) == 3 and all(p["income"] > 0 for p in trend["points"])

    assert client.get("/api/reports/category-breakdown", params={"start_date": "2026-05-01", "end_date": "2026-01-01"},
                      headers=demo_headers).status_code == 400
    empty = client.get("/api/reports/monthly", headers=user.headers).json()
    assert empty["total_income"] == 0 and empty["savings_rate"] == 0


def test_dashboard_and_load_demo(client, demo_headers, user):
    summary = client.get("/api/dashboard/summary", headers=demo_headers).json()
    expected = summary["cash_balance_total"] + summary["total_investments_value"] + summary["goals_saved_total"]
    assert summary["total_net_worth"] == pytest.approx(expected, abs=0.05)
    assert summary["budget_alerts"]  # demo verisinde aşılan / uyarı veren bütçe var
    assert sum(i["percentage"] for i in summary["asset_distribution"]) == pytest.approx(100, abs=0.1)

    res = client.post("/api/dashboard/load-demo", headers=user.headers)
    assert res.status_code == 201 and res.json()["account_count"] == 4
    for account in res.json()["accounts"]:
        assert account["available_balance"] >= 0
    assert client.post("/api/dashboard/load-demo", headers=user.headers).status_code == 409
