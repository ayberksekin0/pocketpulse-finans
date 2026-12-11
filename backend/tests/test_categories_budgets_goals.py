"""Kategori, bütçe ve finansal hedef testleri."""
from datetime import date, datetime, timedelta


# ------------------------------------------------------------------ Kategoriler
def test_categories_system_and_personal(client, user, admin_headers):
    cats = client.get("/api/categories", headers=user.headers).json()
    market = next(c for c in cats if c["name"] == "Market")
    assert market["is_system"] is True

    # aynı isimde kişisel kategori → 409
    res = client.post("/api/categories", json={"name": "market", "category_type": "EXPENSE"}, headers=user.headers)
    assert res.status_code == 409

    res = client.post("/api/categories", json={"name": "Kahve", "category_type": "EXPENSE", "color": "#A16207"},
                      headers=user.headers)
    assert res.status_code == 201 and res.json()["is_system"] is False
    kahve = res.json()
    user.categories["Kahve"] = kahve["id"]

    # normal kullanıcı sistem kategorisini değiştiremez → 403, admin değiştirebilir
    assert client.patch(f"/api/categories/{market['id']}", json={"color": "#000000"},
                        headers=user.headers).status_code == 403
    assert client.delete(f"/api/categories/{market['id']}", headers=user.headers).status_code == 403
    res = client.patch(f"/api/categories/{market['id']}", json={"icon": "cart"}, headers=admin_headers)
    assert res.status_code == 200

    # geçersiz renk → 422
    assert client.patch(f"/api/categories/{kahve['id']}", json={"color": "kırmızı"},
                        headers=user.headers).status_code == 422

    # kullanımdaki kategori silinemez (409), türü değiştirilemez (400)
    user.add_tx("INCOME", user.cash_account_id, "Maaş", 500)
    assert user.add_tx("EXPENSE", user.cash_account_id, "Kahve", 50).status_code == 201
    assert client.delete(f"/api/categories/{kahve['id']}", headers=user.headers).status_code == 409
    assert client.patch(f"/api/categories/{kahve['id']}", json={"category_type": "INCOME"},
                        headers=user.headers).status_code == 400

    res = client.post("/api/categories", json={"name": "Geçici", "category_type": "INCOME"}, headers=user.headers)
    assert client.delete(f"/api/categories/{res.json()['id']}", headers=user.headers).status_code == 204


def test_admin_creates_system_category(client, admin_headers, user):
    res = client.post("/api/admin/categories", json={"name": "Evcil Hayvan", "category_type": "EXPENSE"},
                      headers=admin_headers)
    assert res.status_code == 201 and res.json()["is_system"] is True
    names = [c["name"] for c in client.get("/api/categories", headers=user.headers).json()]
    assert "Evcil Hayvan" in names
    assert client.post("/api/admin/categories", json={"name": "X", "category_type": "EXPENSE"},
                       headers=user.headers).status_code == 403


# ---------------------------------------------------------------------- Bütçeler
def test_budget_rules_and_warnings(client, user):
    now = datetime.now()
    acc = user.create_account(opening_balance=20000)
    base = {"year": now.year, "month": now.month}

    # gelir kategorisine bütçe konamaz
    res = client.post("/api/budgets", json={**base, "category_id": user.categories["Maaş"], "limit_amount": 100},
                      headers=user.headers)
    assert res.status_code == 400

    res = client.post("/api/budgets", json={**base, "category_id": user.categories["Eğlence"],
                                            "limit_amount": 1000, "alert_threshold": 80}, headers=user.headers)
    assert res.status_code == 201
    budget = res.json()
    assert budget["status"] == "NORMAL" and budget["spent_amount"] == 0

    # aynı kategori + dönem → 409
    assert client.post("/api/budgets", json={**base, "category_id": user.categories["Eğlence"], "limit_amount": 5},
                       headers=user.headers).status_code == 409

    res = user.add_tx("EXPENSE", acc["id"], "Eğlence", 850)
    assert res.status_code == 201 and len(res.json()["warnings"]) == 1  # %85 → uyarı
    res = user.add_tx("EXPENSE", acc["id"], "Eğlence", 300)
    assert "aşıldı" in res.json()["warnings"][0]

    b = client.get(f"/api/budgets/{budget['id']}", headers=user.headers).json()
    assert b["spent_amount"] == 1150 and b["status"] == "EXCEEDED" and b["remaining_amount"] == -150

    overview = client.get("/api/budgets/overview", headers=user.headers).json()
    assert overview["exceeded_count"] == 1

    res = client.patch(f"/api/budgets/{budget['id']}", json={"limit_amount": 2000}, headers=user.headers)
    assert res.json()["status"] == "NORMAL"
    res = client.put(f"/api/budgets/{budget['id']}", headers=user.headers,
                     json={**base, "category_id": user.categories["Eğlence"], "limit_amount": 1200, "alert_threshold": 90})
    assert res.status_code == 200 and res.json()["status"] == "WARNING"
    assert client.get("/api/budgets", params={"status": "WARNING"}, headers=user.headers).json()[0]["id"] == budget["id"]
    assert client.delete(f"/api/budgets/{budget['id']}", headers=user.headers).status_code == 204

    assert client.post("/api/budgets", json={**base, "month": 13, "category_id": 1, "limit_amount": 1},
                       headers=user.headers).status_code == 422


# ---------------------------------------------------------------------- Hedefler
def test_goal_lifecycle(client, user):
    acc = user.create_account(opening_balance=10000)
    future = (date.today() + timedelta(days=90)).isoformat()

    assert client.post("/api/goals", json={"title": "Geçmiş", "target_amount": 100, "deadline": "2020-01-01"},
                       headers=user.headers).status_code == 400

    res = client.post("/api/goals", json={"title": "Tatil", "target_amount": 5000, "deadline": future},
                      headers=user.headers)
    assert res.status_code == 201
    goal = res.json()
    assert goal["status"] == "ACTIVE" and goal["monthly_required_saving"] > 0

    res = client.post(f"/api/goals/{goal['id']}/deposit", json={"amount": 3000, "account_id": acc["id"]},
                      headers=user.headers)
    assert res.status_code == 200
    assert res.json()["goal"]["current_amount"] == 3000 and res.json()["transaction"]["goal_id"] == goal["id"]
    assert user.balance(acc["id"]) == 7000

    # bakiyeden fazla aktarılamaz
    assert client.post(f"/api/goals/{goal['id']}/deposit", json={"amount": 999999, "account_id": acc["id"]},
                       headers=user.headers).status_code == 400

    res = client.post(f"/api/goals/{goal['id']}/deposit", json={"amount": 2000}, headers=user.headers)
    assert res.json()["goal"]["status"] == "COMPLETED" and "Tebrikler" in res.json()["detail"]
    assert client.post(f"/api/goals/{goal['id']}/deposit", json={"amount": 1},
                       headers=user.headers).status_code == 400

    # mevcut birikimden fazla çekilemez
    assert client.post(f"/api/goals/{goal['id']}/withdraw", json={"amount": 6000},
                       headers=user.headers).status_code == 400
    res = client.post(f"/api/goals/{goal['id']}/withdraw", json={"amount": 1000, "account_id": acc["id"]},
                      headers=user.headers)
    assert res.status_code == 200 and user.balance(acc["id"]) == 8000

    # hedef aktarım kaydı /transactions üzerinden silinemez
    tx_id = res.json()["transaction"]["id"]
    assert client.delete(f"/api/transactions/{tx_id}", headers=user.headers).status_code == 400

    res = client.patch(f"/api/goals/{goal['id']}", json={"target_amount": 8000}, headers=user.headers)
    assert res.json()["status"] == "ACTIVE" and res.json()["remaining_amount"] == 4000

    assert client.delete(f"/api/goals/{goal['id']}", headers=user.headers).status_code == 409
    assert client.delete(f"/api/goals/{goal['id']}?force=true", headers=user.headers).status_code == 204
