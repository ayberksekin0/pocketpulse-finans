"""
Hesap (Account) İş Kuralları
============================
Bakiye formülü:
    bakiye = açılış bakiyesi
             + GELİR + SATIŞ(hesaba yatan) + gelen TRANSFER
             − GİDER − ALIŞ(hesaptan ödenen) − giden TRANSFER

Kurallar:
  • Nakit / banka / birikim hesaplarının bakiyesi 0'ın altına düşemez.
  • Kredi kartı bakiyesi en fazla −(kredi limiti) olabilir.
  • Arşivlenmiş hesaba yeni işlem girilemez.
"""
from typing import Dict, Optional

from sqlalchemy import case, func, or_
from sqlalchemy.orm import Session

from backend.app import models, schemas
from backend.app.enums import AccountType
from backend.app.exceptions import BusinessRuleError
from backend.app.services.common import fmt, get_owned_or_404, money
from backend.app.services.market import to_base

T = models.Transaction
_POSITIVE_TYPES = ("INCOME", "SELL")  # account_id üzerinde bakiyeyi artıran türler


def _movement_query(db: Session, user_id: int, account_id: Optional[int] = None):
    """Her hesap için (çıkış/giriş) net hareketi hesaplayan iki sorgu."""
    signed = case((T.transaction_type.in_(_POSITIVE_TYPES), T.amount), else_=-T.amount)
    q_source = db.query(T.account_id, func.coalesce(func.sum(signed), 0.0)).filter(
        T.user_id == user_id, T.account_id.isnot(None)
    )
    q_target = db.query(T.target_account_id, func.coalesce(func.sum(T.amount), 0.0)).filter(
        T.user_id == user_id, T.target_account_id.isnot(None), T.transaction_type == "TRANSFER"
    )
    if account_id is not None:
        q_source = q_source.filter(T.account_id == account_id)
        q_target = q_target.filter(T.target_account_id == account_id)
    return q_source.group_by(T.account_id), q_target.group_by(T.target_account_id)


def movement_map(db: Session, user_id: int, account_id: Optional[int] = None) -> Dict[int, float]:
    q_source, q_target = _movement_query(db, user_id, account_id)
    result: Dict[int, float] = {}
    for acc_id, total in q_source.all():
        result[acc_id] = result.get(acc_id, 0.0) + float(total)
    for acc_id, total in q_target.all():
        result[acc_id] = result.get(acc_id, 0.0) + float(total)
    return result


def compute_balance(db: Session, account: models.Account) -> float:
    movement = movement_map(db, account.user_id, account.id).get(account.id, 0.0)
    return money(account.opening_balance + movement)


def min_allowed_balance(account: models.Account) -> float:
    if account.account_type == AccountType.CREDIT_CARD.value:
        return -float(account.credit_limit or 0.0)
    return 0.0


def ensure_balance_allowed(db: Session, account: models.Account) -> None:
    """
    Bekleyen (flush edilmiş) değişikliklerden sonra hesap bakiyesini kontrol eder.
    Kural ihlal edilirse BusinessRuleError fırlatılır ve istek geri alınır (rollback).
    """
    db.flush()
    balance = compute_balance(db, account)
    floor = min_allowed_balance(account)
    if balance < floor - 0.005:
        if account.account_type == AccountType.CREDIT_CARD.value:
            raise BusinessRuleError(
                f"Kredi kartı limiti yetersiz: '{account.name}' için bu işlem sonrasında borç "
                f"{fmt(abs(balance))} {account.currency} olacaktı; limit {fmt(account.credit_limit)} {account.currency}."
            )
        raise BusinessRuleError(
            f"Yetersiz bakiye: '{account.name}' hesabının bakiyesi bu işlem sonrasında "
            f"{fmt(balance)} {account.currency} olacaktı. Bakiye 0'ın altına düşemez."
        )


def get_account_for_user(db: Session, user: models.User, account_id: int,
                         for_new_transaction: bool = False) -> models.Account:
    account = get_owned_or_404(db, models.Account, account_id, user, "Hesap")
    if for_new_transaction and account.is_archived:
        raise BusinessRuleError(f"'{account.name}' hesabı arşivlenmiş; bu hesaba yeni işlem eklenemez.")
    return account


def transaction_count(db: Session, account: models.Account) -> int:
    return db.query(func.count(T.id)).filter(
        or_(T.account_id == account.id, T.target_account_id == account.id)
    ).scalar() or 0


def to_response(db: Session, account: models.Account,
                movements: Optional[Dict[int, float]] = None) -> schemas.AccountResponse:
    if movements is None:
        movements = movement_map(db, account.user_id, account.id)
    balance = money(account.opening_balance + movements.get(account.id, 0.0))
    available = balance + (account.credit_limit if account.account_type == AccountType.CREDIT_CARD.value else 0.0)
    return schemas.AccountResponse(
        id=account.id,
        name=account.name,
        account_type=account.account_type,
        currency=account.currency,
        opening_balance=money(account.opening_balance),
        credit_limit=money(account.credit_limit),
        description=account.description,
        is_archived=account.is_archived,
        created_at=account.created_at,
        balance=balance,
        available_balance=money(available),
        balance_in_base=money(to_base(balance, account.currency)),
        transaction_count=transaction_count(db, account),
    )
