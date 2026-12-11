"""
Genel Bakış (Dashboard)  –  /api/dashboard
Kullanıcının tüm finansal durumunu tek istekte özetler.
"""
from typing import List

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session, selectinload

from backend.app import models, schemas
from backend.app.config import BASE_CURRENCY
from backend.app.database import get_db
from backend.app.enums import BudgetStatus, GoalStatus
from backend.app.exceptions import ConflictError
from backend.app.routers.docs import AUTH_ERRORS, errors
from backend.app.security import get_current_user
from backend.app.services import accounts as account_service
from backend.app.services import budgets as budget_service
from backend.app.services import goals as goal_service
from backend.app.services import transactions as tx_service
from backend.app.services.common import money, month_range, now_local
from backend.app.services.investments import to_asset_response
from backend.app.services.market import to_base
from backend.app.services.reports import totals_by_type

router = APIRouter(prefix="/api/dashboard", tags=["Genel Bakış (Dashboard)"], responses=AUTH_ERRORS)

PALETTE = ["#0F5562", "#E5992B", "#3F8590", "#6FA7B0", "#C67E18",
           "#A3C9CF", "#66736E", "#24302C", "#5F5AA2", "#9C4E7B"]


def build_summary(db: Session, user: models.User) -> schemas.DashboardSummary:
    # 1) Hesaplar
    accounts = db.query(models.Account).filter(
        models.Account.user_id == user.id, models.Account.is_archived.is_(False)
    ).order_by(models.Account.id).all()
    movements = account_service.movement_map(db, user.id)
    account_items = [account_service.to_response(db, a, movements) for a in accounts]
    cash_total = sum(a.balance_in_base for a in account_items)

    # 2) Yatırımlar
    assets = [to_asset_response(a) for a in db.query(models.Asset).filter(models.Asset.user_id == user.id).all()]
    inv_value = sum(a.current_value_in_base for a in assets)
    inv_cost = sum(to_base(a.total_cost, a.currency) for a in assets)
    inv_pnl = inv_value - inv_cost
    distribution = [
        schemas.AssetDistributionItem(
            name=a.name, symbol=a.symbol, asset_type=a.asset_type.value,
            current_value=a.current_value_in_base,
            percentage=round(a.current_value_in_base / inv_value * 100.0, 2) if inv_value else 0.0,
            color=PALETTE[i % len(PALETTE)],
        )
        for i, a in enumerate(sorted(assets, key=lambda x: x.current_value_in_base, reverse=True))
    ]

    # 3) Hedefler
    all_goals = db.query(models.FinancialGoal).filter(models.FinancialGoal.user_id == user.id) \
        .order_by(models.FinancialGoal.deadline.asc()).all()
    goals_saved = sum(g.current_amount for g in all_goals)
    goal_items = [goal_service.to_response(g) for g in all_goals]
    active_goals = [g for g in goal_items if g.status != GoalStatus.COMPLETED][:4]

    # 4) Bu ayın nakit akışı
    now = now_local()
    start, end = month_range(now.year, now.month)
    month_totals = totals_by_type(db, user.id, start, end)
    income, expense = month_totals["INCOME"], month_totals["EXPENSE"]

    # 5) Bu ayın bütçe uyarıları
    budgets = db.query(models.Budget).filter(
        models.Budget.user_id == user.id, models.Budget.year == now.year, models.Budget.month == now.month
    ).all()
    alerts = [b for b in (budget_service.to_response(db, b) for b in budgets) if b.status != BudgetStatus.NORMAL]

    # 6) Son işlemler
    T = models.Transaction
    recent = db.query(T).options(selectinload(T.account), selectinload(T.category), selectinload(T.target_account),
                                 selectinload(T.goal)) \
        .filter(T.user_id == user.id).order_by(T.transaction_date.desc(), T.id.desc()).limit(6).all()

    portfolio_count = db.query(models.Portfolio).filter(models.Portfolio.user_id == user.id).count()

    return schemas.DashboardSummary(
        base_currency=BASE_CURRENCY,
        total_net_worth=money(cash_total + inv_value + goals_saved),
        cash_balance_total=money(cash_total),
        total_investments_value=money(inv_value),
        total_investments_cost=money(inv_cost),
        total_investments_pnl=money(inv_pnl),
        total_investments_pnl_percent=round(inv_pnl / inv_cost * 100.0, 2) if inv_cost else 0.0,
        goals_saved_total=money(goals_saved),
        this_month_income=money(income),
        this_month_expense=money(expense),
        this_month_net=money(income - expense),
        savings_rate=round((income - expense) / income * 100.0, 2) if income > 0 else 0.0,
        account_count=len(account_items),
        portfolio_count=portfolio_count,
        asset_count=len(assets),
        accounts=account_items,
        asset_distribution=distribution,
        budget_alerts=alerts,
        recent_transactions=[tx_service.to_response(t) for t in recent],
        goals=active_goals,
    )


@router.get("/summary", response_model=schemas.DashboardSummary, summary="Finansal durum özeti")
def dashboard_summary(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    """
    **Net Değer = Hesap bakiyeleri + Yatırımların güncel değeri + Hedeflerdeki birikim** (TRY)

    Ayrıca bu ayın geliri/gideri, tasarruf oranı, varlık dağılımı (pasta grafik için),
    bütçe uyarıları, son işlemler ve aktif hedefler döner.
    """
    return build_summary(db, current_user)


@router.get("/insights", response_model=List[schemas.Insight], summary="Akıllı içgörüler")
def dashboard_insights(
    limit: int = Query(5, ge=1, le=10),
    db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user),
):
    """
    Kayıtlarınızdan kurallarla üretilen kısa cümleler: bütçe riski (ay sonu tahmini), kategori bazında
    geçen aya göre değişim, tasarruf oranı, hedef durumu, portföy yoğunlaşması, en çok harcanan gün,
    ayın en büyük harcaması. Yalnızca anlamlı sonuç olan kurallar döner.
    """
    from backend.app.services import insights as insight_service

    return insight_service.build(db, current_user, limit)


@router.post("/load-demo", response_model=schemas.DashboardSummary, status_code=status.HTTP_201_CREATED,
             summary="Hesabıma örnek veri yükle", responses=errors(409))
def load_demo_data(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    """
    Boş bir hesaba örnek hesaplar, işlemler, bütçeler, hedefler ve portföyler ekler.
    Hesapta zaten işlem varsa veriler karışmasın diye **409** döner.
    """
    from backend.app.seed import populate_user_samples

    if db.query(models.Transaction).filter(models.Transaction.user_id == current_user.id).first():
        raise ConflictError("Hesabınızda zaten işlem kayıtları var; örnek veri yalnızca boş hesaba yüklenebilir.")
    populate_user_samples(db, current_user)
    return build_summary(db, current_user)
