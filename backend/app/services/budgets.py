"""
Bütçe (Budget) İş Kuralları
===========================
  • Bütçe yalnızca GİDER (EXPENSE) kategorisi için tanımlanabilir.
  • Aynı kategori + aynı ay için yalnızca bir bütçe olabilir (409).
  • Harcanan tutar = o ay, o kategorideki tüm giderlerin TRY karşılığı.
  • Durum:  kullanım < eşik → NORMAL,  eşik ≤ kullanım < %100 → WARNING,  ≥ %100 → EXCEEDED
  • Yeni bir gider eklendiğinde ilgili bütçe eşiği aşılırsa yanıtta uyarı döner.
  • Ay sonu tahmini (içinde bulunulan ay için):
        günlük hız  = harcanan / max(geçen gün, 7)     (ilk hafta tek bir büyük harcama tahmini şişirmesin)
        tahmin      = harcanan + günlük hız × kalan gün
        bitiş günü  = bugün + (limit − harcanan) / günlük hız   (ay içine düşüyorsa)
"""
import calendar
import math
from datetime import date, datetime, timedelta
from typing import List, Optional, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app import models, schemas
from backend.app.enums import BudgetStatus
from backend.app.services.common import TR_MONTHS, fmt, money, month_range, now_local, pct, period_label
from backend.app.services.market import to_base

T = models.Transaction


def spent_amount(db: Session, user_id: int, category_id: int, year: int, month: int) -> float:
    start, end = month_range(year, month)
    rows = (
        db.query(T.currency, func.coalesce(func.sum(T.amount), 0.0))
        .filter(
            T.user_id == user_id,
            T.category_id == category_id,
            T.transaction_type == "EXPENSE",
            T.transaction_date >= start,
            T.transaction_date < end,
        )
        .group_by(T.currency)
        .all()
    )
    return money(sum(to_base(float(total), cur) for cur, total in rows))


def evaluate(limit_amount: float, spent: float, threshold: int):
    usage = (spent / limit_amount * 100.0) if limit_amount > 0 else 0.0
    if usage >= 100:
        return usage, BudgetStatus.EXCEEDED, f"Bütçe limiti aşıldı! Limitin {pct(usage)} harcandı."
    if usage >= threshold:
        return usage, BudgetStatus.WARNING, f"Dikkat: limitin {pct(usage)} harcandı (uyarı eşiği %{threshold})."
    return usage, BudgetStatus.NORMAL, f"Bütçe kontrol altında: limitin {pct(usage)} harcandı."


def forecast(limit_amount: float, spent: float, year: int, month: int,
             now: Optional[datetime] = None) -> Tuple[float, Optional[date], str]:
    """(ay sonu tahmini, bütçenin biteceği gün, açıklama) döndürür."""
    now = now or now_local()
    days_in_month = calendar.monthrange(year, month)[1]
    if (year, month) < (now.year, now.month):
        return spent, None, "Ay tamamlandı; tahmin yerine gerçek harcama gösteriliyor."
    if (year, month) > (now.year, now.month):
        return spent, None, "Bu ay henüz başlamadı."
    elapsed = now.day
    daily = spent / max(elapsed, 7)
    projected = money(spent + daily * (days_in_month - elapsed))
    exhaust: Optional[date] = None
    if spent >= limit_amount:
        text = f"Limit aşıldı. Bu hızla ay sonunda {fmt(projected)} TRY harcanmış olacak."
    elif daily > 0:
        candidate = now.date() + timedelta(days=math.ceil((limit_amount - spent) / daily))
        if candidate.month == month and candidate.year == year:
            exhaust = candidate
            text = (f"Bu hızla bütçe {candidate.day} {TR_MONTHS[month - 1]} günü biter. "
                    f"Ay sonu tahmini: {fmt(projected)} TRY.")
        else:
            text = f"Bu hızla ay sonunda yaklaşık {fmt(projected)} TRY harcanır; limitin altında kalırsınız."
    else:
        text = "Bu ay henüz harcama yok."
    return projected, exhaust, text


def to_response(db: Session, budget: models.Budget) -> schemas.BudgetResponse:
    spent = spent_amount(db, budget.user_id, budget.category_id, budget.year, budget.month)
    usage, status, message = evaluate(budget.limit_amount, spent, budget.alert_threshold)
    projected, exhaust, forecast_text = forecast(budget.limit_amount, spent, budget.year, budget.month)
    p_usage, p_status, _ = evaluate(budget.limit_amount, projected, budget.alert_threshold)
    return schemas.BudgetResponse(
        id=budget.id,
        category_id=budget.category_id,
        category_name=budget.category.name if budget.category else "-",
        year=budget.year,
        month=budget.month,
        period_label=period_label(budget.year, budget.month),
        limit_amount=money(budget.limit_amount),
        alert_threshold=budget.alert_threshold,
        spent_amount=spent,
        remaining_amount=money(budget.limit_amount - spent),
        usage_percentage=round(usage, 2),
        status=status,
        status_message=message,
        projected_spent=projected,
        projected_usage_percentage=round(p_usage, 2),
        projected_status=p_status,
        exhaust_date=exhaust,
        forecast_message=forecast_text,
        created_at=budget.created_at,
    )


def warnings_after_expense(db: Session, user_id: int, category_id: int, tx_date: datetime) -> List[str]:
    """Bir gider kaydından sonra ilgili ayın bütçesi eşik/limit aşıyorsa uyarı mesajı üretir."""
    budget = (
        db.query(models.Budget)
        .filter(
            models.Budget.user_id == user_id,
            models.Budget.category_id == category_id,
            models.Budget.year == tx_date.year,
            models.Budget.month == tx_date.month,
        )
        .first()
    )
    if not budget:
        return []
    db.flush()
    resp = to_response(db, budget)
    if resp.status == BudgetStatus.EXCEEDED:
        return [
            f"'{resp.category_name}' bütçeniz {resp.period_label} için aşıldı: "
            f"{fmt(resp.spent_amount)} / {fmt(resp.limit_amount)} TRY (%{resp.usage_percentage:.0f})."
        ]
    if resp.status == BudgetStatus.WARNING:
        return [
            f"'{resp.category_name}' bütçenizin {pct(resp.usage_percentage, 'acc')} kullandınız "
            f"({fmt(resp.spent_amount)} / {fmt(resp.limit_amount)} TRY)."
        ]
    return []
