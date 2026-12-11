"""
Gelir & Gider İşlemleri  –  /api/transactions

Kullanıcı bu uç noktadan yalnızca INCOME (gelir) ve EXPENSE (gider) girebilir.
  • TRANSFER kayıtları  → /api/accounts/transfer ve /api/goals/{id}/deposit|withdraw
  • BUY / SELL kayıtları → /api/assets (alım) ve /api/assets/{id}/sell (satış)
üzerinden otomatik oluşur; böylece bakiye / portföy tutarlılığı bozulamaz.
"""
from datetime import date, datetime, time, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, selectinload

from backend.app import models, schemas
from backend.app.config import BASE_CURRENCY
from backend.app.database import get_db
from backend.app.enums import TransactionSort, TransactionType
from backend.app.exceptions import BusinessRuleError, NotFoundError
from backend.app.routers.categories import get_visible_category
from backend.app.routers.docs import AUTH_ERRORS, errors
from backend.app.security import get_current_user
from backend.app.services import accounts as account_service
from backend.app.services import budgets as budget_service
from backend.app.services import transactions as tx_service
from backend.app.services.common import money, normalize_tx_date
from backend.app.services.market import to_base

router = APIRouter(prefix="/api/transactions", tags=["Gelir & Gider İşlemleri"], responses=AUTH_ERRORS)

T = models.Transaction
_LOAD = (selectinload(T.account), selectinload(T.target_account), selectinload(T.category), selectinload(T.goal))


def _get_tx(db: Session, user: models.User, tx_id: int) -> models.Transaction:
    tx = db.query(T).options(*_LOAD).filter(T.id == tx_id, T.user_id == user.id).first()
    if not tx:
        raise NotFoundError("İşlem kaydı")
    return tx


def _check_category_matches(category: models.Category, tx_type: str) -> None:
    if category.category_type != tx_type:
        kind = "gelir" if category.category_type == "INCOME" else "gider"
        raise BusinessRuleError(
            f"'{category.name}' bir {kind} kategorisidir; {tx_type} türündeki işlemde kullanılamaz."
        )


def _apply_cash_changes(db: Session, user: models.User, tx: models.Transaction, changes: dict):
    """PUT ve PATCH için ortak güncelleme mantığı. Uyarı listesi döndürür."""
    if tx.transaction_type not in ("INCOME", "EXPENSE"):
        raise BusinessRuleError(
            f"{tx.transaction_type} türündeki işlemler düzenlenemez; ilgili modül (hesap transferi, "
            "hedef veya yatırım) üzerinden yönetilir."
        )
    old_account = tx.account
    new_type = changes.get("transaction_type", tx.transaction_type)
    new_type = new_type.value if hasattr(new_type, "value") else new_type

    new_account = account_service.get_account_for_user(
        db, user, changes.get("account_id", tx.account_id), for_new_transaction=True
    )
    category = get_visible_category(db, user, changes.get("category_id", tx.category_id))
    _check_category_matches(category, new_type)

    tx.transaction_type = new_type
    tx.account_id = new_account.id
    tx.category_id = category.id
    tx.currency = new_account.currency
    if "amount" in changes:
        tx.amount = changes["amount"]
    if "transaction_date" in changes:
        tx.transaction_date = normalize_tx_date(changes["transaction_date"])
    if "description" in changes:
        tx.description = changes["description"]

    account_service.ensure_balance_allowed(db, new_account)
    if old_account is not None and old_account.id != new_account.id:
        account_service.ensure_balance_allowed(db, old_account)

    if new_type == "EXPENSE":
        return budget_service.warnings_after_expense(db, user.id, category.id, tx.transaction_date)
    return []


@router.get("", response_model=schemas.TransactionListResponse, summary="İşlemleri listele (filtre + sayfalama)")
def list_transactions(
    transaction_type: Optional[TransactionType] = Query(None),
    account_id: Optional[int] = Query(None, description="Bu hesaba ait (giden veya gelen) işlemler"),
    category_id: Optional[int] = Query(None),
    portfolio_id: Optional[int] = Query(None),
    start_date: Optional[date] = Query(None, description="Bu tarihten itibaren (dahil)"),
    end_date: Optional[date] = Query(None, description="Bu tarihe kadar (dahil)"),
    min_amount: Optional[float] = Query(None, ge=0),
    max_amount: Optional[float] = Query(None, ge=0),
    search: Optional[str] = Query(None, description="Açıklama veya sembolde arama"),
    sort: TransactionSort = Query(TransactionSort.DATE_DESC),
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Sonuçlar sayfalı döner: `total` filtreye uyan toplam kayıt sayısıdır."""
    if start_date and end_date and start_date > end_date:
        raise BusinessRuleError("Başlangıç tarihi bitiş tarihinden sonra olamaz.")

    q = db.query(T).filter(T.user_id == current_user.id)
    if transaction_type:
        q = q.filter(T.transaction_type == transaction_type.value)
    if account_id is not None:
        q = q.filter(or_(T.account_id == account_id, T.target_account_id == account_id))
    if category_id is not None:
        q = q.filter(T.category_id == category_id)
    if portfolio_id is not None:
        q = q.filter(T.portfolio_id == portfolio_id)
    if start_date:
        q = q.filter(T.transaction_date >= datetime.combine(start_date, time.min))
    if end_date:
        q = q.filter(T.transaction_date < datetime.combine(end_date + timedelta(days=1), time.min))
    if min_amount is not None:
        q = q.filter(T.amount >= min_amount)
    if max_amount is not None:
        q = q.filter(T.amount <= max_amount)
    if search:
        pattern = f"%{search.strip()}%"
        q = q.filter(or_(T.description.ilike(pattern), T.symbol.ilike(pattern)))

    total = q.count()
    order = {
        TransactionSort.DATE_DESC: (T.transaction_date.desc(), T.id.desc()),
        TransactionSort.DATE_ASC: (T.transaction_date.asc(), T.id.asc()),
        TransactionSort.AMOUNT_DESC: (T.amount.desc(),),
        TransactionSort.AMOUNT_ASC: (T.amount.asc(),),
    }[sort]
    rows = q.options(*_LOAD).order_by(*order).offset(offset).limit(limit).all()
    return {"total": total, "limit": limit, "offset": offset, "items": [tx_service.to_response(t) for t in rows]}


@router.post("", response_model=schemas.TransactionResponse, status_code=status.HTTP_201_CREATED,
             summary="Gelir veya gider ekle", responses=errors(400, 404))
def create_transaction(data: schemas.TransactionCreate, db: Session = Depends(get_db),
                       current_user: models.User = Depends(get_current_user)):
    """
    Bir hesaba gelir (INCOME) veya gider (EXPENSE) kaydeder; hesap bakiyesi otomatik değişir.

    İş kuralları:
    - Hesap ve kategori kullanıcıya ait olmalı → **404**
    - Kategori türü işlem türüyle uyumlu olmalı (gider kategorisiyle gelir girilemez) → **400**
    - Gider, hesabın bakiyesini 0'ın altına düşüremez (kredi kartında limit aşılamaz) → **400**
    - İşlem tarihi gelecekte olamaz → **400**
    - Gider ilgili ayın bütçesini aşarsa kayıt yapılır ve yanıttaki `warnings` alanında uyarı döner
    """
    account = account_service.get_account_for_user(db, current_user, data.account_id, for_new_transaction=True)
    category = get_visible_category(db, current_user, data.category_id)
    _check_category_matches(category, data.transaction_type.value)

    tx = models.Transaction(
        user_id=current_user.id,
        transaction_type=data.transaction_type.value,
        account_id=account.id,
        category_id=category.id,
        amount=data.amount,
        currency=account.currency,
        transaction_date=normalize_tx_date(data.transaction_date),
        description=data.description,
    )
    db.add(tx)
    warnings = []
    if tx.transaction_type == "EXPENSE":
        account_service.ensure_balance_allowed(db, account)
        warnings = budget_service.warnings_after_expense(db, current_user.id, category.id, tx.transaction_date)
    db.commit()
    db.refresh(tx)
    return tx_service.to_response(tx, warnings)


@router.get("/summary", response_model=schemas.CashflowSummary, summary="Nakit akışı özeti")
def cashflow_summary(
    start_date: Optional[date] = Query(None),
    end_date: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Seçilen tarih aralığında toplam gelir, gider ve yatırım hareketleri (TRY'ye çevrilmiş)."""
    q = db.query(T.transaction_type, T.currency, func.sum(T.amount), func.count(T.id)).filter(
        T.user_id == current_user.id
    )
    if start_date:
        q = q.filter(T.transaction_date >= datetime.combine(start_date, time.min))
    if end_date:
        q = q.filter(T.transaction_date < datetime.combine(end_date + timedelta(days=1), time.min))
    totals = {"INCOME": 0.0, "EXPENSE": 0.0, "BUY": 0.0, "SELL": 0.0, "TRANSFER": 0.0}
    count = 0
    for tx_type, currency, total, n in q.group_by(T.transaction_type, T.currency).all():
        totals[tx_type] += to_base(float(total or 0.0), currency)
        count += n
    return schemas.CashflowSummary(
        start_date=start_date, end_date=end_date, base_currency=BASE_CURRENCY,
        total_income=money(totals["INCOME"]),
        total_expense=money(totals["EXPENSE"]),
        net_cash_flow=money(totals["INCOME"] - totals["EXPENSE"]),
        total_investment_buy=money(totals["BUY"]),
        total_investment_sell=money(totals["SELL"]),
        transaction_count=count,
    )


@router.get("/{tx_id}", response_model=schemas.TransactionResponse, summary="İşlem detayı",
            responses=errors(404))
def get_transaction(tx_id: int, db: Session = Depends(get_db),
                    current_user: models.User = Depends(get_current_user)):
    return tx_service.to_response(_get_tx(db, current_user, tx_id))


@router.put("/{tx_id}", response_model=schemas.TransactionResponse,
            summary="Gelir/gider kaydını tamamen güncelle (PUT)", responses=errors(400, 404))
def replace_transaction(tx_id: int, data: schemas.TransactionReplace, db: Session = Depends(get_db),
                        current_user: models.User = Depends(get_current_user)):
    """Tüm alanlar gönderilmelidir. Bakiye ve kategori kuralları yeniden kontrol edilir."""
    tx = _get_tx(db, current_user, tx_id)
    warnings = _apply_cash_changes(db, current_user, tx, data.model_dump())
    db.commit()
    db.refresh(tx)
    return tx_service.to_response(tx, warnings)


@router.patch("/{tx_id}", response_model=schemas.TransactionResponse,
              summary="Gelir/gider kaydını kısmen güncelle (PATCH)", responses=errors(400, 404))
def update_transaction(tx_id: int, data: schemas.TransactionUpdate, db: Session = Depends(get_db),
                       current_user: models.User = Depends(get_current_user)):
    """Yalnızca gönderilen alanlar değişir. TRANSFER / BUY / SELL kayıtları düzenlenemez (**400**)."""
    tx = _get_tx(db, current_user, tx_id)
    warnings = _apply_cash_changes(db, current_user, tx, data.model_dump(exclude_unset=True, exclude_none=True))
    db.commit()
    db.refresh(tx)
    return tx_service.to_response(tx, warnings)


@router.delete("/{tx_id}", status_code=status.HTTP_204_NO_CONTENT, summary="İşlemi sil",
               responses=errors(400, 404))
def delete_transaction(tx_id: int, db: Session = Depends(get_db),
                       current_user: models.User = Depends(get_current_user)):
    """
    - INCOME / EXPENSE ve hesaplar arası TRANSFER silinebilir; silme sonrası bakiye kuralı kontrol edilir
      (ör. harcanmış bir geliri silmek bakiyeyi eksiye düşürecekse **400**).
    - BUY / SELL kayıtları yatırım denetim izi olduğu için silinemez (**400**).
    - Hedef aktarımları silinemez; hedeften para çekme işlemi kullanılmalıdır (**400**).
    """
    tx = _get_tx(db, current_user, tx_id)
    if tx.transaction_type in ("BUY", "SELL"):
        raise BusinessRuleError("Yatırım alım/satım kayıtları silinemez; portföy geçmişinin bütünlüğü korunur.")
    if tx.transaction_type == "TRANSFER" and tx.goal_id is not None:
        raise BusinessRuleError("Hedef aktarımları silinemez. Bunun yerine /api/goals/{id}/withdraw kullanın.")

    affected = [a for a in (tx.account, tx.target_account) if a is not None]
    db.delete(tx)
    for account in affected:
        account_service.ensure_balance_allowed(db, account)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
