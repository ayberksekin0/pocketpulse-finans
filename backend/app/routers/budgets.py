"""
Bütçe Uç Noktaları  –  /api/budgets
Bütçe kuralları için bkz. services/budgets.py
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from backend.app import models, schemas
from backend.app.database import get_db
from backend.app.enums import BudgetStatus
from backend.app.exceptions import BusinessRuleError, ConflictError
from backend.app.routers.categories import get_visible_category
from backend.app.routers.docs import AUTH_ERRORS, errors
from backend.app.security import get_current_user
from backend.app.services import budgets as budget_service
from backend.app.services.common import get_owned_or_404, money, now_local, period_label

router = APIRouter(prefix="/api/budgets", tags=["Bütçeler"], responses=AUTH_ERRORS)


def _validate(db: Session, user: models.User, category_id: int, year: int, month: int,
              exclude_id: Optional[int] = None) -> models.Category:
    category = get_visible_category(db, user, category_id)
    if category.category_type != "EXPENSE":
        raise BusinessRuleError(f"Bütçe yalnızca gider kategorileri için tanımlanabilir; '{category.name}' bir gelir kategorisi.")
    q = db.query(models.Budget).filter(
        models.Budget.user_id == user.id, models.Budget.category_id == category_id,
        models.Budget.year == year, models.Budget.month == month,
    )
    if exclude_id is not None:
        q = q.filter(models.Budget.id != exclude_id)
    if q.first():
        raise ConflictError(f"'{category.name}' kategorisi için {period_label(year, month)} dönemine ait bir bütçe zaten var.")
    return category


def _apply_changes(db: Session, user: models.User, budget: models.Budget, changes: dict) -> None:
    category_id = changes.get("category_id", budget.category_id)
    year = changes.get("year", budget.year)
    month = changes.get("month", budget.month)
    _validate(db, user, category_id, year, month, exclude_id=budget.id)
    for key, value in changes.items():
        setattr(budget, key, value)


@router.get("", response_model=List[schemas.BudgetResponse], summary="Bütçeleri listele")
def list_budgets(
    year: Optional[int] = Query(None, ge=2000, le=2100),
    month: Optional[int] = Query(None, ge=1, le=12),
    status_filter: Optional[BudgetStatus] = Query(None, alias="status", description="NORMAL / WARNING / EXCEEDED"),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Her bütçe için o ay **harcanan tutar, kalan tutar, kullanım yüzdesi ve durum** hesaplanır."""
    q = db.query(models.Budget).filter(models.Budget.user_id == current_user.id)
    if year is not None:
        q = q.filter(models.Budget.year == year)
    if month is not None:
        q = q.filter(models.Budget.month == month)
    items = [budget_service.to_response(db, b) for b in
             q.order_by(models.Budget.year.desc(), models.Budget.month.desc(), models.Budget.id).all()]
    if status_filter is not None:
        items = [b for b in items if b.status == status_filter]
    return items


@router.get("/overview", response_model=schemas.BudgetOverview, summary="Aylık bütçe özeti")
def budget_overview(
    year: Optional[int] = Query(None, ge=2000, le=2100, description="Boşsa içinde bulunulan yıl"),
    month: Optional[int] = Query(None, ge=1, le=12, description="Boşsa içinde bulunulan ay"),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Seçilen aydaki tüm bütçelerin toplam limit / harcama durumu."""
    now = now_local()
    year, month = year or now.year, month or now.month
    budgets = db.query(models.Budget).filter(
        models.Budget.user_id == current_user.id, models.Budget.year == year, models.Budget.month == month
    ).all()
    items = [budget_service.to_response(db, b) for b in budgets]
    total_limit = sum(b.limit_amount for b in items)
    total_spent = sum(b.spent_amount for b in items)
    return schemas.BudgetOverview(
        year=year, month=month, period_label=period_label(year, month),
        total_limit=money(total_limit), total_spent=money(total_spent),
        total_remaining=money(total_limit - total_spent),
        usage_percentage=round(total_spent / total_limit * 100.0, 2) if total_limit else 0.0,
        exceeded_count=sum(1 for b in items if b.status == BudgetStatus.EXCEEDED),
        warning_count=sum(1 for b in items if b.status == BudgetStatus.WARNING),
        budgets=items,
    )


@router.post("", response_model=schemas.BudgetResponse, status_code=status.HTTP_201_CREATED,
             summary="Aylık bütçe oluştur", responses=errors(400, 404, 409))
def create_budget(data: schemas.BudgetCreate, db: Session = Depends(get_db),
                  current_user: models.User = Depends(get_current_user)):
    """
    - Yalnızca **gider** kategorisine bütçe konabilir → **400**
    - Aynı kategori + aynı ay için ikinci bütçe açılamaz → **409**
    """
    _validate(db, current_user, data.category_id, data.year, data.month)
    budget = models.Budget(user_id=current_user.id, **data.model_dump())
    db.add(budget)
    db.commit()
    db.refresh(budget)
    return budget_service.to_response(db, budget)


@router.get("/{budget_id}", response_model=schemas.BudgetResponse, summary="Bütçe detayı",
            responses=errors(404))
def get_budget(budget_id: int, db: Session = Depends(get_db),
               current_user: models.User = Depends(get_current_user)):
    return budget_service.to_response(db, get_owned_or_404(db, models.Budget, budget_id, current_user, "Bütçe"))


@router.put("/{budget_id}", response_model=schemas.BudgetResponse,
            summary="Bütçeyi tamamen güncelle (PUT)", responses=errors(400, 404, 409))
def replace_budget(budget_id: int, data: schemas.BudgetReplace, db: Session = Depends(get_db),
                   current_user: models.User = Depends(get_current_user)):
    budget = get_owned_or_404(db, models.Budget, budget_id, current_user, "Bütçe")
    _apply_changes(db, current_user, budget, data.model_dump())
    db.commit()
    db.refresh(budget)
    return budget_service.to_response(db, budget)


@router.patch("/{budget_id}", response_model=schemas.BudgetResponse,
              summary="Bütçeyi kısmen güncelle (PATCH)", responses=errors(400, 404, 409))
def update_budget(budget_id: int, data: schemas.BudgetUpdate, db: Session = Depends(get_db),
                  current_user: models.User = Depends(get_current_user)):
    budget = get_owned_or_404(db, models.Budget, budget_id, current_user, "Bütçe")
    _apply_changes(db, current_user, budget, data.model_dump(exclude_unset=True, exclude_none=True))
    db.commit()
    db.refresh(budget)
    return budget_service.to_response(db, budget)


@router.delete("/{budget_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Bütçeyi sil",
               responses=errors(404))
def delete_budget(budget_id: int, db: Session = Depends(get_db),
                  current_user: models.User = Depends(get_current_user)):
    budget = get_owned_or_404(db, models.Budget, budget_id, current_user, "Bütçe")
    db.delete(budget)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
