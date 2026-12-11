"""Hesap, işlem ve bakiye kuralları testleri."""
from datetime import datetime, timedelta


def test_account_crud(client, user):
    acc = user.create_account(name="Ziraat", opening_balance=5000)
    assert acc["balance"] == 5000 and acc["transaction_count"] == 0

    res = client.put(f"/api/accounts/{acc['id']}", headers=user.headers, json={
        "name": "Ziraat Vadesiz", "account_type": "BANK", "currency": "TRY", "opening_balance": 6000,
        "credit_limit": 0, "description": "PUT ile güncellendi", "is_archived": False})
    assert res.status_code == 200 and res.json()["balance"] == 6000

    res = client.patch(f"/api/accounts/{acc['id']}", json={"description": "PATCH"}, headers=user.headers)
    assert res.status_code == 200 and res.json()["name"] == "Ziraat Vadesiz"

    assert client.delete(f"/api/accounts/{acc['id']}", headers=user.headers).status_code == 204
    assert client.get(f"/api/accounts/{acc['id']}", headers=user.headers).status_code == 404


def test_account_rules(client, user):
    user.create_account(name="Tekil")
    res = client.post("/api/accounts", json={"name": "tekil", "account_type": "CASH"}, headers=user.headers)
    assert res.status_code == 409
    res = client.post("/api/accounts", json={"name": "X", "account_type": "BANK", "credit_limit": 5000},
                      headers=user.headers)
    assert res.status_code == 422


def test_income_and_expense_change_balance(client, user):
    acc = user.create_account(opening_balance=1000)
    assert user.add_tx("INCOME", acc["id"], "Maaş", 4000).status_code == 201
    res = user.add_tx("EXPENSE", acc["id"], "Market", 1500.5, description="Market")
    assert res.status_code == 201
    assert res.json()["category_name"] == "Market" and res.json()["account_name"] == acc["name"]
    assert user.balance(acc["id"]) == 3499.5


def test_expense_cannot_exceed_balance(client, user):
    acc = user.create_account(opening_balance=100)
    res = user.add_tx("EXPENSE", acc["id"], "Market", 150)
    assert res.status_code == 400
    assert "Yetersiz bakiye" in res.json()["detail"]
    assert user.balance(acc["id"]) == 100  # işlem geri alındı


def test_credit_card_can_go_negative_until_limit(client, user):
    cc = user.create_account(name="Kart", account_type="CREDIT_CARD", opening_balance=0, credit_limit=1000)
    assert user.add_tx("EXPENSE", cc["id"], "Market", 800).status_code == 201
    assert user.balance(cc["id"]) == -800
    res = user.add_tx("EXPENSE", cc["id"], "Market", 300)
    assert res.status_code == 400 and "limit" in res.json()["detail"]
    # limit borcun altına düşürülemez
    res = client.patch(f"/api/accounts/{cc['id']}", json={"credit_limit": 500}, headers=user.headers)
    assert res.status_code == 400


def test_category_type_must_match_transaction_type(client, user):
    res = user.add_tx("INCOME", user.cash_account_id, "Market", 100)
    assert res.status_code == 400


def test_future_date_rejected(client, user):
    future = (datetime.now() + timedelta(days=3)).isoformat()
    res = user.add_tx("INCOME", user.cash_account_id, "Maaş", 100, transaction_date=future)
    assert res.status_code == 400 and "gelecekte" in res.json()["detail"]


def test_transaction_update_and_delete(client, user):
    acc = user.create_account(opening_balance=0)
    income = user.add_tx("INCOME", acc["id"], "Maaş", 1000).json()
    expense = user.add_tx("EXPENSE", acc["id"], "Faturalar", 400).json()

    res = client.patch(f"/api/transactions/{expense['id']}", json={"amount": 500}, headers=user.headers)
    assert res.status_code == 200 and user.balance(acc["id"]) == 500

    res = client.put(f"/api/transactions/{expense['id']}", headers=user.headers, json={
        "transaction_type": "EXPENSE", "account_id": acc["id"], "category_id": user.categories["Kira"],
        "amount": 600, "transaction_date": datetime.now().replace(microsecond=0).isoformat(),
        "description": "PUT"})
    assert res.status_code == 200 and res.json()["category_name"] == "Kira"

    # harcanmış geliri silmek bakiyeyi eksiye düşürür → 400
    assert client.delete(f"/api/transactions/{income['id']}", headers=user.headers).status_code == 400
    assert client.delete(f"/api/transactions/{expense['id']}", headers=user.headers).status_code == 204
    assert client.delete(f"/api/transactions/{income['id']}", headers=user.headers).status_code == 204
    assert user.balance(acc["id"]) == 0


def test_transfer_rules(client, user):
    bank = user.create_account(name="Banka", opening_balance=5000)
    usd = user.create_account(name="Dolar", currency="USD", account_type="SAVINGS", opening_balance=100)

    res = client.post("/api/accounts/transfer", headers=user.headers,
                      json={"from_account_id": bank["id"], "to_account_id": user.cash_account_id, "amount": 2000})
    assert res.status_code == 201 and res.json()["transaction_type"] == "TRANSFER"
    assert user.balance(bank["id"]) == 3000 and user.balance(user.cash_account_id) == 2000

    bad = [
        ({"from_account_id": bank["id"], "to_account_id": bank["id"], "amount": 1}, "aynı olamaz"),
        ({"from_account_id": bank["id"], "to_account_id": usd["id"], "amount": 1}, "para birimli"),
        ({"from_account_id": bank["id"], "to_account_id": user.cash_account_id, "amount": 99999}, "Yetersiz"),
    ]
    for payload, text in bad:
        res = client.post("/api/accounts/transfer", json=payload, headers=user.headers)
        assert res.status_code == 400 and text in res.json()["detail"], res.text

    # İşlemi olan hesap silinemez, arşivlenebilir; arşivli hesaba işlem girilemez
    assert client.delete(f"/api/accounts/{bank['id']}", headers=user.headers).status_code == 409
    assert client.patch(f"/api/accounts/{bank['id']}", json={"is_archived": True}, headers=user.headers).status_code == 200
    assert user.add_tx("INCOME", bank["id"], "Maaş", 10).status_code == 400
    names = [a["name"] for a in client.get("/api/accounts", headers=user.headers).json()]
    assert "Banka" not in names


def test_currency_change_blocked_when_transactions_exist(client, user):
    acc = user.create_account(opening_balance=0)
    user.add_tx("INCOME", acc["id"], "Maaş", 10)
    res = client.patch(f"/api/accounts/{acc['id']}", json={"currency": "USD"}, headers=user.headers)
    assert res.status_code == 400


def test_transaction_list_filters_and_pagination(client, user):
    acc = user.create_account(opening_balance=10000)
    for amount in (100, 200, 300):
        user.add_tx("EXPENSE", acc["id"], "Market", amount, description=f"Market {amount}")
    user.add_tx("INCOME", acc["id"], "Maaş", 5000)

    res = client.get("/api/transactions", params={"transaction_type": "EXPENSE", "limit": 2,
                                                  "sort": "amount_desc"}, headers=user.headers).json()
    assert res["total"] == 3 and len(res["items"]) == 2 and res["items"][0]["amount"] == 300
    res = client.get("/api/transactions", params={"search": "Market 2"}, headers=user.headers).json()
    assert res["total"] == 1
    res = client.get("/api/transactions", params={"min_amount": 250}, headers=user.headers).json()
    assert {t["amount"] for t in res["items"]} == {300, 5000}

    summary = client.get("/api/transactions/summary", headers=user.headers).json()
    assert summary["total_income"] == 5000 and summary["total_expense"] == 600 and summary["net_cash_flow"] == 4400


def test_other_users_transaction_is_404(client, demo_headers, user):
    tx_id = client.get("/api/transactions", headers=demo_headers).json()["items"][0]["id"]
    assert client.get(f"/api/transactions/{tx_id}", headers=user.headers).status_code == 404
    assert client.delete(f"/api/transactions/{tx_id}", headers=user.headers).status_code == 404
