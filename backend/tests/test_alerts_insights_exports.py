"""Fiyat alarmları, ay sonu tahmini, hedef tahmini, içgörüler ve dışa aktarma testleri."""
import io
from datetime import date, datetime, timedelta

import pytest

from backend.app.services import budgets as budget_service
from backend.app.services import market


@pytest.fixture
def clean_market():
    market.reset_state_for_tests()
    yield
    market.reset_state_for_tests()


def _set_price(symbol, price, currency="USD", asset_type="CRYPTO"):
    """Bellekteki fiyatı değiştirir (gerçek bir fiyat güncellemesini taklit eder)."""
    market._store([{"symbol": symbol, "name": symbol, "asset_type": asset_type, "currency": currency,
                    "price": price, "change_24h": 0.0, "change_amount": 0.0, "high_24h": price,
                    "low_24h": price, "source": "BINANCE"}], persist=False)


# ------------------------------------------------------------------ Alarmlar
def test_alert_rules(client, user, clean_market):
    h = user.headers
    gram = client.get("/api/market/quote", params={"symbol": "GRAMALTIN"}).json()["price"]

    res = client.post("/api/alerts", json={"symbol": "gram altın", "condition": "BELOW", "target_price": round(gram - 100, 2)}, headers=h)
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["symbol"] == "GRAMALTIN" and body["status"] == "ACTIVE" and body["distance_percent"] < 0

    # hedef yanlış tarafta → 400 (kurulduğu anda tetiklenirdi)
    res = client.post("/api/alerts", json={"symbol": "GRAMALTIN", "condition": "BELOW", "target_price": gram + 100}, headers=h)
    assert res.status_code == 400 and "düşük olmalıdır" in res.json()["detail"]
    res = client.post("/api/alerts", json={"symbol": "BTC", "condition": "ABOVE", "target_price": 1000}, headers=h)
    assert res.status_code == 400

    # aynı alarm ikinci kez → 409, bilinmeyen sembol → 404, negatif hedef → 422
    assert client.post("/api/alerts", json={"symbol": "GRAMALTIN", "condition": "BELOW", "target_price": round(gram - 100, 2)},
                       headers=h).status_code == 409
    assert client.post("/api/alerts", json={"symbol": "YOKBOYLE1", "condition": "ABOVE", "target_price": 5},
                       headers=h).status_code == 404
    assert client.post("/api/alerts", json={"symbol": "BTC", "condition": "ABOVE", "target_price": -5},
                       headers=h).status_code == 422

    # başka kullanıcı göremez / silemez → 404
    from conftest import NewUser
    other = NewUser(client)
    assert client.get(f"/api/alerts/{body['id']}", headers=other.headers).status_code == 404
    assert client.delete(f"/api/alerts/{body['id']}", headers=other.headers).status_code == 404
    assert client.delete(f"/api/alerts/{body['id']}", headers=h).status_code == 204


def test_alert_triggers_and_notifies(client, user, clean_market):
    h = user.headers
    res = client.post("/api/alerts", json={"symbol": "BTC", "condition": "ABOVE", "target_price": 90000}, headers=h)
    alert_id = res.json()["id"]
    assert client.get("/api/alerts/notifications", headers=h).json() == []

    _set_price("BTCUSDT", 95000.0)  # fiyat hedefin üstüne çıktı
    notes = client.get("/api/alerts/notifications", headers=h).json()
    assert len(notes) == 1 and notes[0]["status"] == "TRIGGERED" and notes[0]["triggered_price"] == 95000.0

    assert client.post("/api/alerts/notifications/read", headers=h).json()["count"] == 1
    assert client.get("/api/alerts/notifications", headers=h).json() == []
    assert client.get("/api/alerts", params={"status": "TRIGGERED"}, headers=h).json()[0]["id"] == alert_id

    # tetiklenmiş alarmı aynı hedefle yeniden başlatmak → 400 (fiyat zaten hedefin üstünde)
    assert client.patch(f"/api/alerts/{alert_id}", json={"is_active": True}, headers=h).status_code == 400
    # yeni hedefle yeniden başlat → ACTIVE
    res = client.patch(f"/api/alerts/{alert_id}", json={"target_price": 120000}, headers=h)
    assert res.status_code == 200 and res.json()["status"] == "ACTIVE"
    # durdur → PAUSED
    assert client.patch(f"/api/alerts/{alert_id}", json={"is_active": False}, headers=h).json()["status"] == "PAUSED"


# ---------------------------------------------------------- Ay sonu tahmini
def test_budget_forecast_math():
    # 10 Kasım'da 600 TL harcanmış, limit 1000: günlük 60 → ay sonu 600 + 60×20 = 1800; bitiş 10 + ⌈400/60⌉ = 17 Kasım
    projected, exhaust, text = budget_service.forecast(1000, 600, 2026, 11, now=datetime(2026, 11, 10, 12))
    assert projected == 1800 and exhaust == date(2026, 11, 17) and "17 Kasım" in text
    # ilk hafta: en az 7 günlük ortalama alınır (2 Kasım'da 700 → günlük 100, 2'ye bölünmez)
    projected, _, _ = budget_service.forecast(5000, 700, 2026, 11, now=datetime(2026, 11, 2, 9))
    assert projected == 700 + 100 * 28
    # geçmiş ay: tahmin = gerçek
    assert budget_service.forecast(1000, 400, 2026, 9, now=datetime(2026, 11, 10))[0] == 400


def test_budget_response_includes_forecast_and_insight(client, user):
    today = date.today()
    res = client.post("/api/budgets", json={"category_id": user.categories["Market"], "year": today.year,
                                             "month": today.month, "limit_amount": 1000}, headers=user.headers)
    assert res.status_code == 201
    assert user.add_tx("EXPENSE", user.cash_account_id, "Market", 1200, description="Büyük market").status_code == 400  # bakiye yok
    acc = user.create_account(opening_balance=50000)
    assert user.add_tx("EXPENSE", acc["id"], "Market", 1200, description="Büyük market").status_code == 201
    budget = client.get("/api/budgets", headers=user.headers).json()[0]
    assert budget["projected_status"] == "EXCEEDED" and budget["projected_spent"] >= 1200 and budget["forecast_message"]

    insights = client.get("/api/dashboard/insights", headers=user.headers).json()
    kinds = [i["kind"] for i in insights]
    assert kinds[0] == "budget_risk" and "largest_expense" in kinds
    assert all(i["tone"] in {"positive", "negative", "neutral"} for i in insights)


def test_goal_projection(client, user):
    later = (date.today() + timedelta(days=365)).isoformat()
    soon = (date.today() + timedelta(days=60)).isoformat()
    g1 = client.post("/api/goals", json={"title": "Bisiklet", "target_amount": 12000, "deadline": later}, headers=user.headers).json()
    g2 = client.post("/api/goals", json={"title": "Telefon", "target_amount": 12000, "deadline": soon}, headers=user.headers).json()
    for g in (g1, g2):
        assert client.post(f"/api/goals/{g['id']}/deposit", json={"amount": 3000}, headers=user.headers).status_code == 200
    goals = {g["title"]: g for g in client.get("/api/goals", headers=user.headers).json()}
    # ayda 3000 TL hızla kalan 9000 TL ≈ 90 gün
    assert goals["Bisiklet"]["monthly_pace"] == 3000 and goals["Bisiklet"]["on_track"] is True
    assert goals["Telefon"]["on_track"] is False
    projected = date.fromisoformat(goals["Bisiklet"]["projected_completion_date"])
    assert 85 <= (projected - date.today()).days <= 95


# --------------------------------------------------------------- Dışa aktarma
def test_export_excel(client, demo_headers):
    from openpyxl import load_workbook

    res = client.get("/api/reports/export/transactions.xlsx", headers=demo_headers)
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("application/vnd.openxmlformats")
    assert "attachment" in res.headers["content-disposition"]
    wb = load_workbook(io.BytesIO(res.content))
    assert wb.sheetnames == ["İşlemler", "Özet"]
    assert wb["İşlemler"].max_row > 10
    formulas = [c.value for row in wb["Özet"].iter_rows() for c in row if isinstance(c.value, str) and c.value.startswith("=")]
    assert any(f.startswith("=SUMIFS(") for f in formulas)

    bad = client.get("/api/reports/export/transactions.xlsx", params={"start_date": "2026-05-01", "end_date": "2026-01-01"},
                     headers=demo_headers)
    assert bad.status_code == 400
    assert client.get("/api/reports/export/transactions.xlsx").status_code == 401


def test_export_pdf(client, demo_headers):
    res = client.get("/api/reports/export/monthly.pdf", headers=demo_headers)
    assert res.status_code == 200 and res.headers["content-type"] == "application/pdf"
    assert res.content.startswith(b"%PDF") and len(res.content) > 5000
    assert client.get("/api/reports/export/monthly.pdf", params={"month": 13}, headers=demo_headers).status_code == 422
