"""
Finansal Hedef Uç Noktaları  –  /api/goals
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from backend.app import models, schemas
from backend.app.database import get_db
from backend.app.enums import GoalStatus
from backend.app.exceptions import BusinessRuleError, ConflictError
from backend.app.routers.docs import AUTH_ERRORS, errors
from backend.app.security import get_current_user
from backend.app.services import accounts as account_service
from backend.app.services import goals as goal_service
from backend.app.services import transactions as tx_service
from backend.app.services.common import fmt, get_owned_or_404, money, now_local, today

router = APIRouter(prefix="/api/goals", tags=["Finansal Hedefler"], responses=AUTH_ERRORS)


def _get_goal(db: Session, user: models.User, goal_id: int) -> models.FinancialGoal:
    return get_owned_or_404(db, models.FinancialGoal, goal_id, user, "Finansal hedef")


def _ensure_future(deadline) -> None:
    if deadline <= today():
        raise BusinessRuleError("Hedef tarihi bugünden sonraki bir tarih olmalıdır.")


def _try_account(db: Session, user: models.User, account_id: int) -> models.Account:
    account = account_service.get_account_for_user(db, user, account_id, for_new_transaction=True)
    if account.currency != "TRY":
        raise BusinessRuleError("Hedefler TRY cinsindendir; yalnızca TRY hesaplarıyla para aktarılabilir.")
    return account


@router.get("", response_model=List[schemas.GoalResponse], summary="Hedefleri listele")
def list_goals(
    status_filter: Optional[GoalStatus] = Query(None, alias="status", description="ACTIVE / COMPLETED / OVERDUE"),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Her hedef için ilerleme yüzdesi, kalan gün, durum ve **aylık biriktirilmesi gereken tutar** hesaplanır."""
    goals = db.query(models.FinancialGoal).filter(models.FinancialGoal.user_id == current_user.id) \
        .order_by(models.FinancialGoal.deadline.asc()).all()
    items = [goal_service.to_response(g) for g in goals]
    if status_filter is not None:
        items = [g for g in items if g.status == status_filter]
    return items


@router.post("", response_model=schemas.GoalResponse, status_code=status.HTTP_201_CREATED,
             summary="Yeni hedef oluştur", responses=errors(400))
def create_goal(data: schemas.GoalCreate, db: Session = Depends(get_db),
                current_user: models.User = Depends(get_current_user)):
    """Hedef tarihi bugünden sonra olmalıdır (**400**)."""
    _ensure_future(data.deadline)
    goal = models.FinancialGoal(user_id=current_user.id, **data.model_dump())
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return goal_service.to_response(goal)


@router.get("/{goal_id}", response_model=schemas.GoalResponse, summary="Hedef detayı", responses=errors(404))
def get_goal(goal_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return goal_service.to_response(_get_goal(db, current_user, goal_id))


@router.put("/{goal_id}", response_model=schemas.GoalResponse, summary="Hedefi tamamen güncelle (PUT)",
            responses=errors(400, 404))
def replace_goal(goal_id: int, data: schemas.GoalReplace, db: Session = Depends(get_db),
                 current_user: models.User = Depends(get_current_user)):
    goal = _get_goal(db, current_user, goal_id)
    if data.deadline != goal.deadline:
        _ensure_future(data.deadline)
    for key, value in data.model_dump().items():
        setattr(goal, key, value)
    db.commit()
    db.refresh(goal)
    return goal_service.to_response(goal)


@router.patch("/{goal_id}", response_model=schemas.GoalResponse, summary="Hedefi kısmen güncelle (PATCH)",
              responses=errors(400, 404))
def update_goal(goal_id: int, data: schemas.GoalUpdate, db: Session = Depends(get_db),
                current_user: models.User = Depends(get_current_user)):
    """Biriken tutar burada değiştirilmez; bunun için **deposit / withdraw** uç noktaları kullanılır."""
    goal = _get_goal(db, current_user, goal_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    if "deadline" in changes and changes["deadline"] != goal.deadline:
        _ensure_future(changes["deadline"])
    for key, value in changes.items():
        setattr(goal, key, value)
    db.commit()
    db.refresh(goal)
    return goal_service.to_response(goal)


@router.post("/{goal_id}/deposit", response_model=schemas.GoalMoneyMoveResponse,
             summary="Hedefe para ekle", responses=errors(400, 404))
def deposit_to_goal(goal_id: int, data: schemas.GoalMoneyMove, db: Session = Depends(get_db),
                    current_user: models.User = Depends(get_current_user)):
    """
    Hedefe birikim ekler.
    - `account_id` verilirse para o **TRY** hesabından çekilir (TRANSFER kaydı oluşur, bakiye kontrol edilir).
    - Tamamlanmış hedefe para eklenemez → **400**
    """
    goal = _get_goal(db, current_user, goal_id)
    if goal.current_amount >= goal.target_amount:
        raise BusinessRuleError("Bu hedef zaten tamamlandı; daha fazla para eklenemez.")

    tx = None
    if data.account_id is not None:
        account = _try_account(db, current_user, data.account_id)
        tx = models.Transaction(
            user_id=current_user.id, transaction_type="TRANSFER", account_id=account.id, goal_id=goal.id,
            amount=data.amount, currency="TRY", transaction_date=now_local(),
            description=data.description or f"'{goal.title}' hedefine birikim",
        )
        db.add(tx)
        account_service.ensure_balance_allowed(db, account)

    goal.current_amount = money(goal.current_amount + data.amount)
    db.commit()
    db.refresh(goal)
    result = goal_service.to_response(goal)
    message = ("Tebrikler! Hedefinize ulaştınız 🎉" if result.status == GoalStatus.COMPLETED
               else f"{fmt(data.amount)} TRY hedefe eklendi. İlerleme: %{result.progress_percentage:.0f}")
    if tx is not None:
        db.refresh(tx)
    return {"detail": message, "goal": result, "transaction": tx_service.to_response(tx) if tx else None}


@router.post("/{goal_id}/withdraw", response_model=schemas.GoalMoneyMoveResponse,
             summary="Hedeften para çek", responses=errors(400, 404))
def withdraw_from_goal(goal_id: int, data: schemas.GoalMoneyMove, db: Session = Depends(get_db),
                       current_user: models.User = Depends(get_current_user)):
    """
    Hedefteki birikimden para çeker. Biriken tutardan fazlası çekilemez → **400**.
    `account_id` verilirse çekilen tutar o TRY hesabına yatırılır.
    """
    goal = _get_goal(db, current_user, goal_id)
    if data.amount > goal.current_amount + 0.005:
        raise BusinessRuleError(
            f"Hedefte yalnızca {fmt(goal.current_amount)} TRY birikim var; {fmt(data.amount)} TRY çekilemez."
        )
    tx = None
    if data.account_id is not None:
        account = _try_account(db, current_user, data.account_id)
        tx = models.Transaction(
            user_id=current_user.id, transaction_type="TRANSFER", target_account_id=account.id, goal_id=goal.id,
            amount=data.amount, currency="TRY", transaction_date=now_local(),
            description=data.description or f"'{goal.title}' hedefinden çekim",
        )
        db.add(tx)
    goal.current_amount = money(goal.current_amount - data.amount)
    db.commit()
    db.refresh(goal)
    if tx is not None:
        db.refresh(tx)
    return {
        "detail": f"{fmt(data.amount)} TRY hedeften çekildi.",
        "goal": goal_service.to_response(goal),
        "transaction": tx_service.to_response(tx) if tx else None,
    }


@router.delete("/{goal_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Hedefi sil",
               responses=errors(404, 409))
def delete_goal(
    goal_id: int,
    force: bool = Query(False, description="true: içinde birikim olsa bile sil"),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """İçinde birikim bulunan hedef, `force=true` verilmedikçe silinmez (**409**)."""
    goal = _get_goal(db, current_user, goal_id)
    if goal.current_amount > 0 and not force:
        raise ConflictError(
            f"'{goal.title}' hedefinde {fmt(goal.current_amount)} TRY birikim var. Önce /withdraw ile "
            "hesabınıza aktarın veya force=true ile silin."
        )
    db.delete(goal)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
