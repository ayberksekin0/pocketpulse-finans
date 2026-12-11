"""Kimlik doğrulama, yetkilendirme ve hata formatı testleri."""
import uuid


def test_health(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["database"] == "connected"


def test_register_creates_user_with_default_account_and_portfolio(client):
    email = f"yeni_{uuid.uuid4().hex[:8]}@example.com"
    res = client.post("/api/auth/register", json={"full_name": "Ayşe Demir", "email": email, "password": "guvenli123"})
    assert res.status_code == 201
    body = res.json()
    assert body["token_type"] == "bearer" and body["access_token"]
    assert body["user"]["role"] == "USER"
    headers = {"Authorization": f"Bearer {body['access_token']}"}
    assert [a["name"] for a in client.get("/api/accounts", headers=headers).json()] == ["Nakit Cüzdan"]
    assert len(client.get("/api/portfolios", headers=headers).json()) == 1


def test_register_duplicate_email_returns_409(client, user):
    res = client.post("/api/auth/register", json={"full_name": "Kopya", "email": user.email, "password": "123456"})
    assert res.status_code == 409
    assert res.json()["error"] == "CONFLICT"


def test_register_validation_errors_are_turkish_and_field_based(client):
    res = client.post("/api/auth/register", json={"full_name": "A", "email": "gecersiz", "password": "123"})
    assert res.status_code == 422
    body = res.json()
    assert body["error"] == "VALIDATION_ERROR"
    fields = {e["field"]: e["message"] for e in body["errors"]}
    assert set(fields) == {"full_name", "email", "password"}
    assert "karakter" in fields["password"]
    assert "e-posta" in fields["email"]


def test_login_wrong_password_401(client, user):
    res = client.post("/api/auth/login", json={"email": user.email, "password": "yanlis"})
    assert res.status_code == 401
    assert res.json()["detail"] == "E-posta veya şifre hatalı."


def test_oauth2_form_login_for_swagger(client, user):
    res = client.post("/api/auth/token", data={"username": user.email, "password": user.password})
    assert res.status_code == 200
    assert res.json()["access_token"]


def test_protected_endpoint_without_token_401(client):
    res = client.get("/api/accounts")
    assert res.status_code == 401
    assert res.headers.get("www-authenticate") == "Bearer"


def test_protected_endpoint_with_invalid_token_401(client):
    res = client.get("/api/accounts", headers={"Authorization": "Bearer bozuk.token.degeri"})
    assert res.status_code == 401


def test_me_and_profile_update(client, user):
    res = client.patch("/api/auth/me", json={"full_name": "Yeni İsim"}, headers=user.headers)
    assert res.status_code == 200 and res.json()["full_name"] == "Yeni İsim"
    res = client.patch("/api/auth/me", json={"email": "demo@pocketpulse.com"}, headers=user.headers)
    assert res.status_code == 409


def test_change_password(client, user):
    res = client.post("/api/auth/change-password",
                      json={"current_password": "yanlis", "new_password": "yeniSifre1"}, headers=user.headers)
    assert res.status_code == 400
    res = client.post("/api/auth/change-password",
                      json={"current_password": user.password, "new_password": "yeniSifre1"}, headers=user.headers)
    assert res.status_code == 200
    assert client.post("/api/auth/login", json={"email": user.email, "password": "yeniSifre1"}).status_code == 200


def test_delete_own_account(client, user):
    assert client.delete("/api/auth/me", headers=user.headers).status_code == 204
    assert client.get("/api/auth/me", headers=user.headers).status_code == 401


def test_users_cannot_see_each_others_data(client, demo_headers, user):
    demo_account_id = client.get("/api/accounts", headers=demo_headers).json()[0]["id"]
    res = client.get(f"/api/accounts/{demo_account_id}", headers=user.headers)
    assert res.status_code == 404


def test_unknown_route_and_wrong_method(client):
    res = client.get("/api/olmayan-uc-nokta")
    assert res.status_code == 404 and res.json()["success"] is False
    res = client.put("/api/health")
    assert res.status_code == 405


def test_admin_endpoints_forbidden_for_normal_user(client, user):
    res = client.get("/api/admin/users", headers=user.headers)
    assert res.status_code == 403
    assert res.json()["error"] == "FORBIDDEN"


def test_admin_can_manage_users(client, admin_headers, user):
    users = client.get("/api/admin/users", headers=admin_headers).json()
    assert any(u["email"] == user.email for u in users)
    # askıya al → giriş 403, mevcut token 403
    res = client.patch(f"/api/admin/users/{user.id}", json={"is_active": False}, headers=admin_headers)
    assert res.status_code == 200 and res.json()["is_active"] is False
    assert client.post("/api/auth/login", json={"email": user.email, "password": user.password}).status_code == 403
    assert client.get("/api/accounts", headers=user.headers).status_code == 403
    # tekrar aktifleştir
    client.patch(f"/api/admin/users/{user.id}", json={"is_active": True}, headers=admin_headers)
    assert client.get("/api/accounts", headers=user.headers).status_code == 200


def test_admin_cannot_demote_or_delete_self(client, admin_headers):
    me = client.get("/api/auth/me", headers=admin_headers).json()
    assert client.patch(f"/api/admin/users/{me['id']}", json={"role": "USER"}, headers=admin_headers).status_code == 400
    assert client.delete(f"/api/admin/users/{me['id']}", headers=admin_headers).status_code == 400


def test_admin_stats_and_delete_user(client, admin_headers, user):
    stats = client.get("/api/admin/stats", headers=admin_headers).json()
    assert stats["total_users"] >= 3 and stats["system_category_count"] >= 10
    assert client.delete(f"/api/admin/users/{user.id}", headers=admin_headers).status_code == 204
    assert client.get(f"/api/admin/users/{user.id}", headers=admin_headers).status_code == 404


def test_expired_token_401(client, user):
    from backend.app import models
    from backend.app.database import SessionLocal
    from backend.app.security import create_access_token

    with SessionLocal() as db:
        token = create_access_token(db.get(models.User, user.id), expires_minutes=-1)
    res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401 and "süreniz doldu" in res.json()["detail"]
