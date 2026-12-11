"""
Kimlik Doğrulama ve Yetkilendirme
=================================
- Şifreler bcrypt ile tek yönlü hash'lenerek saklanır (düz metin asla tutulmaz).
- Girişte JWT (JSON Web Token) üretilir; istemci bu token'ı her istekte
  "Authorization: Bearer <token>" başlığıyla gönderir.
- get_current_user  : token'ı doğrular ve isteği yapan kullanıcıyı döndürür (401/403).
- require_admin     : yalnızca ADMIN rolündeki kullanıcıların geçmesine izin verir (403).
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

import bcrypt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import ExpiredSignatureError, JWTError, jwt
from sqlalchemy.orm import Session

from backend.app import models
from backend.app.config import ACCESS_TOKEN_EXPIRE_MINUTES, JWT_ALGORITHM, JWT_SECRET_KEY
from backend.app.database import get_db
from backend.app.enums import UserRole
from backend.app.exceptions import ForbiddenError, UnauthorizedError

# Swagger'daki "Authorize" butonu: /api/auth/login ile alınan JWT token buraya yapıştırılır.
bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="JWT",
    description="POST /api/auth/login yanıtındaki access_token değerini yapıştırın (başına 'Bearer' yazmayın).",
)


# ------------------------------------------------------------------ Şifreleme
def _to_bytes(password: str) -> bytes:
    # bcrypt en fazla 72 byte'ı dikkate alır; tutarlılık için açıkça kırpıyoruz.
    return password.encode("utf-8")[:72]


def hash_password(password: str) -> str:
    return bcrypt.hashpw(_to_bytes(password), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(_to_bytes(plain_password), hashed_password.encode("utf-8"))
    except ValueError:
        return False


# ----------------------------------------------------------------------- JWT
def create_access_token(user: models.User, expires_minutes: Optional[int] = None) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=expires_minutes or ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user.id),     # token'ın sahibi
        "email": user.email,
        "role": user.role,
        "iat": now,              # oluşturulma zamanı
        "exp": expire,           # son geçerlilik zamanı
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


# -------------------------------------------------------------- Dependencies
def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> models.User:
    token = credentials.credentials.strip() if credentials else None
    if token and token.lower().startswith("bearer "):  # yanlışlıkla "Bearer ..." yapıştırılırsa
        token = token[7:].strip()
    if not token:
        raise UnauthorizedError(
            "Bu işlem için giriş yapmanız gerekiyor. 'Authorization: Bearer <token>' başlığı eksik."
        )
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("sub")
        if user_id is None:
            raise UnauthorizedError("Geçersiz oturum anahtarı (token).")
    except ExpiredSignatureError:
        raise UnauthorizedError("Oturum süreniz doldu. Lütfen tekrar giriş yapın.")
    except JWTError:
        raise UnauthorizedError("Geçersiz oturum anahtarı (token). Lütfen tekrar giriş yapın.")

    user = db.query(models.User).filter(models.User.id == int(user_id)).first()
    if user is None:
        raise UnauthorizedError("Bu token'a ait kullanıcı artık mevcut değil.")
    if not user.is_active:
        raise ForbiddenError("Hesabınız bir yönetici tarafından askıya alınmış.")
    return user


def require_admin(current_user: models.User = Depends(get_current_user)) -> models.User:
    if current_user.role != UserRole.ADMIN.value:
        raise ForbiddenError("Bu işlem yalnızca yönetici (ADMIN) rolündeki kullanıcılar tarafından yapılabilir.")
    return current_user
