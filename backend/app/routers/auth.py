"""
Kimlik Doğrulama Uç Noktaları  –  /api/auth
"""
import time
from collections import defaultdict
from typing import Dict, List

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from backend.app import models, schemas
from backend.app.config import ACCESS_TOKEN_EXPIRE_MINUTES, LOGIN_LOCK_SECONDS, LOGIN_MAX_FAILED_ATTEMPTS
from backend.app.database import get_db
from backend.app.enums import AccountType, UserRole
from backend.app.exceptions import (
    BusinessRuleError, ConflictError, ForbiddenError, TooManyRequestsError, UnauthorizedError,
)
from backend.app.routers.docs import errors
from backend.app.security import create_access_token, get_current_user, hash_password, verify_password

router = APIRouter(prefix="/api/auth", tags=["Kimlik Doğrulama"])


def _token_response(user: models.User) -> dict:
    return {
        "access_token": create_access_token(user),
        "token_type": "bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        "user": user,
    }


# Başarısız giriş denemeleri: (ip, e-posta) → deneme zamanları. Kaba kuvvet saldırısını engeller.
_FAILED_LOGINS: Dict[tuple, List[float]] = defaultdict(list)


def _check_rate_limit(key: tuple) -> None:
    now = time.time()
    attempts = [t for t in _FAILED_LOGINS[key] if now - t < LOGIN_LOCK_SECONDS]
    _FAILED_LOGINS[key] = attempts
    if len(attempts) >= LOGIN_MAX_FAILED_ATTEMPTS:
        wait = int(LOGIN_LOCK_SECONDS - (now - attempts[0])) + 1
        raise TooManyRequestsError(
            f"Çok fazla hatalı giriş denemesi. Lütfen {max(wait // 60, 1)} dakika sonra tekrar deneyin."
        )


def _authenticate(db: Session, email: str, password: str, client_ip: str = "-") -> models.User:
    key = (client_ip, email.lower().strip())
    _check_rate_limit(key)
    user = db.query(models.User).filter(models.User.email == email.lower().strip()).first()
    if not user or not verify_password(password, user.hashed_password):
        _FAILED_LOGINS[key].append(time.time())
        raise UnauthorizedError("E-posta veya şifre hatalı.")
    _FAILED_LOGINS.pop(key, None)
    if not user.is_active:
        raise ForbiddenError("Hesabınız bir yönetici tarafından askıya alınmış. Giriş yapılamaz.")
    return user


@router.post(
    "/register",
    response_model=schemas.TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Yeni kullanıcı kaydı",
    responses=errors(409, 422),
)
def register(user_in: schemas.UserRegister, db: Session = Depends(get_db)):
    """
    Yeni bir kullanıcı hesabı oluşturur ve **hemen giriş yapmış sayılır** (token döner).

    İş kuralları:
    - E-posta adresi benzersiz olmalıdır → aksi halde **409 Conflict**
    - Şifre en az 6 karakter olmalıdır → aksi halde **422**
    - Şifre veritabanında **bcrypt hash** olarak saklanır
    - Kullanıcıya otomatik olarak bir **"Nakit Cüzdan"** hesabı ve **"Ana Portföyüm"** portföyü açılır
    """
    email = user_in.email.lower().strip()
    if db.query(models.User).filter(models.User.email == email).first():
        raise ConflictError("Bu e-posta adresi ile kayıtlı bir kullanıcı zaten mevcut.")

    user = models.User(
        full_name=user_in.full_name,
        email=email,
        hashed_password=hash_password(user_in.password),
        role=UserRole.USER.value,
    )
    db.add(user)
    db.flush()
    db.add(models.Account(user_id=user.id, name="Nakit Cüzdan", account_type=AccountType.CASH.value,
                          currency="TRY", opening_balance=0.0, description="Varsayılan nakit hesabı"))
    db.add(models.Portfolio(user_id=user.id, name="Ana Portföyüm", description="Varsayılan yatırım portföyü"))
    db.commit()
    db.refresh(user)
    return _token_response(user)


@router.post(
    "/login",
    response_model=schemas.TokenResponse,
    summary="Giriş yap (JSON)",
    responses={**errors(401, 403, 422), 429: {"description": "Çok fazla hatalı deneme (5 dk beklenmeli)"}},
)
def login(credentials: schemas.UserLogin, request: Request, db: Session = Depends(get_db)):
    """
    E-posta ve şifre ile giriş yapar, **JWT erişim token'ı** döndürür.
    Frontend bu uç noktayı kullanır. Token, sonraki isteklerde
    `Authorization: Bearer <token>` başlığıyla gönderilmelidir.

    Demo hesap: `demo@pocketpulse.com` / `password123`
    """
    client_ip = request.client.host if request.client else "-"
    return _token_response(_authenticate(db, credentials.email, credentials.password, client_ip))


@router.post(
    "/token",
    response_model=schemas.OAuthTokenResponse,
    summary="Giriş yap (OAuth2 form – Swagger 'Authorize' butonu için)",
    responses=errors(401, 403),
)
def login_for_swagger(request: Request, form_data: OAuth2PasswordRequestForm = Depends(),
                      db: Session = Depends(get_db)):
    """
    OAuth2 standardındaki form tabanlı giriş. Swagger'daki **Authorize 🔓** butonu
    bu uç noktayı kullanır: `username` alanına **e-posta**, `password` alanına şifre yazılır.
    """
    user = _authenticate(db, form_data.username, form_data.password,
                         request.client.host if request.client else "-")
    return {"access_token": create_access_token(user), "token_type": "bearer"}


@router.get("/me", response_model=schemas.UserResponse, summary="Oturumdaki kullanıcının bilgileri",
            responses=errors(401, 403))
def get_me(current_user: models.User = Depends(get_current_user)):
    """Token'a sahip kullanıcının profil bilgilerini döndürür."""
    return current_user


@router.patch("/me", response_model=schemas.UserResponse, summary="Profil bilgilerini güncelle",
              responses=errors(401, 403, 409, 422))
def update_me(
    data: schemas.UserProfileUpdate,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Ad-soyad ve/veya e-posta adresini günceller. Yeni e-posta başka kullanıcıdaysa **409**."""
    if data.email is not None:
        email = data.email.lower().strip()
        if email != current_user.email:
            taken = db.query(models.User).filter(models.User.email == email, models.User.id != current_user.id).first()
            if taken:
                raise ConflictError("Bu e-posta adresi başka bir kullanıcı tarafından kullanılıyor.")
            current_user.email = email
    if data.full_name is not None:
        current_user.full_name = data.full_name
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/change-password", response_model=schemas.MessageResponse, summary="Şifre değiştir",
             responses=errors(400, 401, 403, 422))
def change_password(
    data: schemas.PasswordChange,
    current_user: models.User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Mevcut şifre doğrulandıktan sonra yeni şifre belirlenir. Mevcut şifre yanlışsa **400**."""
    if not verify_password(data.current_password, current_user.hashed_password):
        raise BusinessRuleError("Mevcut şifreniz hatalı.")
    current_user.hashed_password = hash_password(data.new_password)
    db.commit()
    return {"detail": "Şifreniz başarıyla güncellendi."}


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT, summary="Hesabımı kalıcı olarak sil",
               responses=errors(400, 401, 403))
def delete_me(current_user: models.User = Depends(get_current_user), db: Session = Depends(get_db)):
    """
    Kullanıcıyı ve ona ait **tüm verileri** (hesaplar, işlemler, bütçeler, hedefler, portföyler) siler.
    Sistemdeki son yönetici kendi hesabını silemez (**400**).
    """
    if current_user.role == UserRole.ADMIN.value:
        admin_count = db.query(models.User).filter(models.User.role == UserRole.ADMIN.value).count()
        if admin_count <= 1:
            raise BusinessRuleError("Sistemdeki son yönetici hesabı silinemez.")
    db.delete(current_user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
