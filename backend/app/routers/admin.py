"""
Yönetici Uç Noktaları  –  /api/admin
Tüm uç noktalar yalnızca ADMIN rolüne açıktır (rol tabanlı yetkilendirme).
Normal kullanıcı erişmeye çalışırsa 403 Forbidden döner.
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from backend.app import models, schemas
from backend.app.database import get_db
from backend.app.enums import UserRole
from backend.app.exceptions import BusinessRuleError, ConflictError, NotFoundError
from backend.app.routers.categories import category_to_response
from backend.app.routers.docs import AUTH_ERRORS, errors
from backend.app.security import require_admin

router = APIRouter(prefix="/api/admin", tags=["Yönetici (Admin)"], responses=AUTH_ERRORS)


def _admin_user_response(db: Session, user: models.User) -> schemas.AdminUserResponse:
    def count(model):
        return db.query(func.count(model.id)).filter(model.user_id == user.id).scalar() or 0

    return schemas.AdminUserResponse(
        id=user.id, full_name=user.full_name, email=user.email, role=user.role,
        is_active=user.is_active, created_at=user.created_at,
        account_count=count(models.Account),
        transaction_count=count(models.Transaction),
        portfolio_count=count(models.Portfolio),
    )


@router.get("/users", response_model=List[schemas.AdminUserResponse], summary="Tüm kullanıcıları listele")
def list_users(
    search: Optional[str] = Query(None, description="Ad veya e-postada arama"),
    role: Optional[UserRole] = Query(None),
    is_active: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
    _admin: models.User = Depends(require_admin),
):
    q = db.query(models.User)
    if search:
        pattern = f"%{search.strip()}%"
        q = q.filter(or_(models.User.full_name.ilike(pattern), models.User.email.ilike(pattern)))
    if role is not None:
        q = q.filter(models.User.role == role.value)
    if is_active is not None:
        q = q.filter(models.User.is_active == is_active)
    return [_admin_user_response(db, u) for u in q.order_by(models.User.id).all()]


@router.get("/users/{user_id}", response_model=schemas.AdminUserResponse, summary="Kullanıcı detayı",
            responses=errors(404))
def get_user(user_id: int, db: Session = Depends(get_db), _admin: models.User = Depends(require_admin)):
    user = db.get(models.User, user_id)
    if not user:
        raise NotFoundError("Kullanıcı")
    return _admin_user_response(db, user)


@router.patch("/users/{user_id}", response_model=schemas.AdminUserResponse,
              summary="Kullanıcının rolünü / aktiflik durumunu değiştir", responses=errors(400, 404))
def update_user(
    user_id: int,
    data: schemas.AdminUserUpdate,
    db: Session = Depends(get_db),
    admin: models.User = Depends(require_admin),
):
    """
    - `is_active: false` → kullanıcı askıya alınır, giriş yapamaz ve mevcut token'ı **403** alır.
    - `role: ADMIN` → kullanıcı yönetici yapılır.
    - Yönetici kendi rolünü düşüremez veya kendini askıya alamaz (**400**).
    """
    user = db.get(models.User, user_id)
    if not user:
        raise NotFoundError("Kullanıcı")
    if user.id == admin.id and (
        (data.role is not None and data.role != UserRole.ADMIN) or data.is_active is False
    ):
        raise BusinessRuleError("Yönetici kendi yetkisini kaldıramaz veya kendi hesabını askıya alamaz.")
    if data.role is not None:
        user.role = data.role.value
    if data.is_active is not None:
        user.is_active = data.is_active
    db.commit()
    db.refresh(user)
    return _admin_user_response(db, user)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Kullanıcıyı sil",
               responses=errors(400, 404))
def delete_user(user_id: int, db: Session = Depends(get_db), admin: models.User = Depends(require_admin)):
    """Kullanıcıyı ve tüm verilerini siler. Yönetici kendini bu uç noktadan silemez (**400**)."""
    user = db.get(models.User, user_id)
    if not user:
        raise NotFoundError("Kullanıcı")
    if user.id == admin.id:
        raise BusinessRuleError("Kendi hesabınızı yönetici panelinden silemezsiniz.")
    db.delete(user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/stats", response_model=schemas.SystemStats, summary="Sistem istatistikleri")
def system_stats(db: Session = Depends(get_db), _admin: models.User = Depends(require_admin)):
    def count(model, *filters):
        return db.query(func.count(model.id)).filter(*filters).scalar() or 0

    return schemas.SystemStats(
        total_users=count(models.User),
        active_users=count(models.User, models.User.is_active.is_(True)),
        admin_users=count(models.User, models.User.role == UserRole.ADMIN.value),
        total_accounts=count(models.Account),
        total_transactions=count(models.Transaction),
        total_budgets=count(models.Budget),
        total_goals=count(models.FinancialGoal),
        total_portfolios=count(models.Portfolio),
        total_assets=count(models.Asset),
        system_category_count=count(models.Category, models.Category.user_id.is_(None)),
    )


@router.post("/categories", response_model=schemas.CategoryResponse, status_code=status.HTTP_201_CREATED,
             summary="Sistem kategorisi oluştur (tüm kullanıcılara açık)", responses=errors(409))
def create_system_category(
    data: schemas.CategoryCreate,
    db: Session = Depends(get_db),
    _admin: models.User = Depends(require_admin),
):
    exists = db.query(models.Category).filter(
        models.Category.user_id.is_(None),
        func.lower(models.Category.name) == data.name.lower(),
        models.Category.category_type == data.category_type.value,
    ).first()
    if exists:
        raise ConflictError(f"'{data.name}' adında bir sistem kategorisi zaten mevcut.")
    category = models.Category(user_id=None, name=data.name, category_type=data.category_type.value,
                               color=data.color, icon=data.icon)
    db.add(category)
    db.commit()
    db.refresh(category)
    return category_to_response(category)


@router.get("/backups", summary="Veritabanı yedeklerini listele")
def list_backups(_admin: models.User = Depends(require_admin)):
    """Otomatik (günlük) ve elle alınan yedekler; en yenisi en üstte."""
    from backend.app.services import backup
    return backup.list_backups()


@router.post("/backups", status_code=status.HTTP_201_CREATED, summary="Şimdi veritabanı yedeği al",
             responses=errors(400))
def create_backup(_admin: models.User = Depends(require_admin)):
    """SQLite veritabanının o anki kopyasını backend/backups/ klasörüne kaydeder."""
    from backend.app.services import backup
    result = backup.create_backup()
    if result is None:
        raise BusinessRuleError("Yedekleme yalnızca SQLite veritabanı ile desteklenir.")
    return result
