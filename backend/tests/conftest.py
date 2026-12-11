"""
Test ortamı
-----------
Testler gerçek veritabanını (backend/pocketpulse.db) DEĞİL, geçici bir SQLite
dosyasını kullanır ve piyasa servisi çevrimdışı (sabit referans fiyatlar) çalışır.
Böylece testler her makinede aynı sonucu verir.
"""
import os
import sys
import tempfile
import uuid

_TMP_DB = os.path.join(tempfile.mkdtemp(prefix="pocketpulse_test_"), "test.db")
# Varsayılan: geçici SQLite. PostgreSQL ile test etmek için TEST_DATABASE_URL verilebilir
# (bu durumda o veritabanındaki tüm tablolar test başında silinip yeniden oluşturulur).
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_TMP_DB}")
os.environ["MARKET_OFFLINE"] = "1"
os.environ["SEED_DEMO_DATA"] = "1"
os.environ["BACKUP_DIR"] = os.path.join(os.path.dirname(_TMP_DB), "backups")

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    if os.environ.get("TEST_DATABASE_URL"):
        from backend.app.database import Base, engine
        Base.metadata.drop_all(bind=engine)
    with TestClient(app) as c:
        yield c


def _login(client, email, password):
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


@pytest.fixture(scope="session")
def demo_headers(client):
    return _login(client, "demo@pocketpulse.com", "password123")


@pytest.fixture(scope="session")
def admin_headers(client):
    return _login(client, "admin@pocketpulse.com", "admin123")


class NewUser:
    def __init__(self, client):
        self.email = f"test_{uuid.uuid4().hex[:10]}@example.com"
        self.password = "sifre123"
        res = client.post("/api/auth/register",
                          json={"full_name": "Test Kullanıcı", "email": self.email, "password": self.password})
        assert res.status_code == 201, res.text
        body = res.json()
        self.id = body["user"]["id"]
        self.headers = {"Authorization": f"Bearer {body['access_token']}"}
        self.client = client
        cats = client.get("/api/categories", headers=self.headers).json()
        self.categories = {c["name"]: c["id"] for c in cats}
        self.cash_account_id = client.get("/api/accounts", headers=self.headers).json()[0]["id"]

    def create_account(self, **overrides):
        payload = {"name": f"Hesap {uuid.uuid4().hex[:6]}", "account_type": "BANK", "currency": "TRY",
                   "opening_balance": 10000}
        payload.update(overrides)
        res = self.client.post("/api/accounts", json=payload, headers=self.headers)
        assert res.status_code == 201, res.text
        return res.json()

    def add_tx(self, tx_type, account_id, category, amount, **extra):
        payload = {"transaction_type": tx_type, "account_id": account_id,
                   "category_id": self.categories[category], "amount": amount}
        payload.update(extra)
        return self.client.post("/api/transactions", json=payload, headers=self.headers)

    def balance(self, account_id):
        return self.client.get(f"/api/accounts/{account_id}", headers=self.headers).json()["balance"]


@pytest.fixture
def user(client):
    """Her test için temiz, yeni kayıtlı bir kullanıcı."""
    return NewUser(client)
