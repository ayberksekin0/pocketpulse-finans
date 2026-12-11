"""
Kategori Uç Noktaları  –  /api/categories

İki tür kategori vardır:
  • Sistem kategorileri (is_system=true): herkes görür ve kullanır, yalnızca ADMIN değiştirir.
  • Kişisel kategoriler: kullanıcının kendisi oluşturur; yalnızca kendisi görür.
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from backend.app import models, schemas
from backend.app.database import get_db
from backend.app.enums import CategoryType, UserRole
from backend.app.exceptions import BusinessRuleError, ConflictError, ForbiddenError, NotFoundError
from backend.app.routers.docs import AUTH_ERRORS, errors
from backend.app.security import get_current_user

router = APIRouter(prefix="/api/categories", tags=["Kategoriler"], responses=AUTH_ERRORS)


def category_to_response(c: models.Category) -> schemas.CategoryResponse:
    return schemas.CategoryResponse(
        id=c.id, name=c.name, category_type=c.category_type, color=c.color, icon=c.icon,
        is_system=c.user_id is None, created_at=c.created_at,
    )


def get_visible_category(db: Session, user: models.User, category_id: int) -> models.Category:
    """Kullanıcının görebileceği (kendi veya sistem) kategoriyi döndürür; yoksa 404."""
    c = db.query(models.Category).filter(
        models.Category.id == category_id,
        or_(models.Category.user_id == user.id, models.Category.user_id.is_(None)),
    ).first()
    if not c:
        raise NotFoundError("Kategori")
    return c


def _get_editable_category(db: Session, user: models.User, category_id: int) -> models.Category:
    c = get_visible_category(db, user, category_id)
    if c.user_id is None and user.role != UserRole.ADMIN.value:
        raise ForbiddenError("Sistem kategorileri yalnızca yöneticiler tarafından değiştirilebilir veya silinebilir.")
    return c


def _usage_counts(db: Session, category_id: int):
    tx = db.query(func.count(models.Transaction.id)).filter(models.Transaction.category_id == category_id).scalar()
    bd = db.query(func.count(models.Budget.id)).filter(models.Budget.category_id == category_id).scalar()
    return tx or 0, bd or 0


def _ensure_unique(db: Session, user: models.User, name: str, ctype: str, exclude_id: Optional[int] = None,
                   system: bool = False):
    q = db.query(models.Category).filter(
        func.lower(models.Category.name) == name.lower(),
        models.Category.category_type == ctype,
    )
    q = q.filter(models.Category.user_id.is_(None)) if system else q.filter(
        or_(models.Category.user_id == user.id, models.Category.user_id.is_(None))
    )
    if exclude_id is not None:
        q = q.filter(models.Category.id != exclude_id)
    if q.first():
        raise ConflictError(f"'{name}' adında bir {'gelir' if ctype == 'INCOME' else 'gider'} kategorisi zaten mevcut.")


def _apply_changes(db: Session, user: models.User, c: models.Category, changes: dict) -> None:
    new_name = changes.get("name", c.name)
    new_type = changes.get("category_type", c.category_type)
    if hasattr(new_type, "value"):
        new_type = new_type.value
    if new_type != c.category_type:
        tx_count, budget_count = _usage_counts(db, c.id)
        if tx_count or budget_count:
            raise BusinessRuleError(
                f"Bu kategori {tx_count} işlem ve {budget_count} bütçede kullanıldığı için türü değiştirilemez."
            )
    if new_name.lower() != c.name.lower() or new_type != c.category_type:
        _ensure_unique(db, user, new_name, new_type, exclude_id=c.id, system=c.user_id is None)
    for key, value in changes.items():
        setattr(c, key, value.value if hasattr(value, "value") else value)


@router.get("", response_model=List[schemas.CategoryResponse], summary="Kategorileri listele")
def list_categories(
    category_type: Optional[CategoryType] = Query(None, description="INCOME veya EXPENSE"),
    only_mine: bool = Query(False, description="true: yalnızca kişisel kategoriler"),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Sistem kategorileri + kullanıcının kendi kategorileri döner."""
    q = db.query(models.Category)
    q = q.filter(models.Category.user_id == current_user.id) if only_mine else q.filter(
        or_(models.Category.user_id == current_user.id, models.Category.user_id.is_(None))
    )
    if category_type is not None:
        q = q.filter(models.Category.category_type == category_type.value)
    rows = q.order_by(models.Category.category_type, models.Category.name).all()
    return [category_to_response(c) for c in rows]


@router.post("", response_model=schemas.CategoryResponse, status_code=status.HTTP_201_CREATED,
             summary="Kişisel kategori oluştur", responses=errors(409))
def create_category(
    data: schemas.CategoryCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Aynı isim ve türde (kendi veya sistem) kategori varsa **409 Conflict**."""
    _ensure_unique(db, current_user, data.name, data.category_type.value)
    c = models.Category(user_id=current_user.id, name=data.name, category_type=data.category_type.value,
                        color=data.color, icon=data.icon)
    db.add(c)
    db.commit()
    db.refresh(c)
    return category_to_response(c)


@router.get("/{category_id}", response_model=schemas.CategoryResponse, summary="Kategori detayı",
            responses=errors(404))
def get_category(category_id: int, db: Session = Depends(get_db),
                 current_user: models.User = Depends(get_current_user)):
    return category_to_response(get_visible_category(db, current_user, category_id))


@router.put("/{category_id}", response_model=schemas.CategoryResponse,
            summary="Kategoriyi tamamen güncelle (PUT)", responses=errors(400, 404, 409))
def replace_category(
    category_id: int,
    data: schemas.CategoryCreate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Tüm alanlar gönderilmelidir. Sistem kategorisini normal kullanıcı değiştiremez (**403**)."""
    c = _get_editable_category(db, current_user, category_id)
    _apply_changes(db, current_user, c, data.model_dump())
    db.commit()
    db.refresh(c)
    return category_to_response(c)


@router.patch("/{category_id}", response_model=schemas.CategoryResponse,
              summary="Kategoriyi kısmen güncelle (PATCH)", responses=errors(400, 404, 409))
def update_category(
    category_id: int,
    data: schemas.CategoryUpdate,
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Yalnızca gönderilen alanlar güncellenir. Kullanımdaki kategorinin türü değiştirilemez (**400**)."""
    c = _get_editable_category(db, current_user, category_id)
    _apply_changes(db, current_user, c, data.model_dump(exclude_unset=True, exclude_none=True))
    db.commit()
    db.refresh(c)
    return category_to_response(c)


@router.delete("/{category_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Kategoriyi sil",
               responses=errors(404, 409))
def delete_category(category_id: int, db: Session = Depends(get_db),
                    current_user: models.User = Depends(get_current_user)):
    """İşlem veya bütçelerde kullanılan kategori silinemez (**409 Conflict**)."""
    c = _get_editable_category(db, current_user, category_id)
    tx_count, budget_count = _usage_counts(db, c.id)
    if tx_count or budget_count:
        raise ConflictError(
            f"'{c.name}' kategorisi {tx_count} işlem ve {budget_count} bütçede kullanılıyor; silinemez. "
            "Önce bu kayıtları başka bir kategoriye taşıyın veya silin."
        )
    db.delete(c)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
