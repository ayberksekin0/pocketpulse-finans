"""
Akıllı İçgörüler
================
Kullanıcının kayıtlarından kurallarla üretilen kısa, anlaşılır cümleler (yapay zekâ kullanılmaz).
Her kural yalnızca anlamlı bir sonuç varsa içgörü üretir; en önemli olanlar önce gelir:

  1. Bütçe riski      : ay sonu tahmini limiti aşan ilk bütçe (bitiş günüyle)
  2. Kategori değişimi: bu ayın şu ana kadarki harcaması ↔ geçen ayın aynı dönemi (≥ %20 ve ≥ 250 TL fark)
  3. Tasarruf oranı   : bu ay gelirin ne kadarı kaldı
  4. Hedef            : son tarihe yetişemeyecek ya da tamamlanmaya çok yakın hedef
  5. Yoğunlaşma       : portföyün %40'ından fazlası tek varlıktaysa
  6. Haftanın günü    : son 90 günde en çok harcama yapılan gün
  7. En büyük harcama : bu ayın en büyük tek gideri
"""
from collections import defaultdict
from datetime import timedelta
from typing import List

from sqlalchemy.orm import Session

from backend.app import models, schemas
from backend.app.enums import BudgetStatus, GoalStatus
from backend.app.services import budgets as budget_service
from backend.app.services import goals as goal_service
from backend.app.services.common import TR_MONTHS, fmt, month_range, now_local, pct, shift_month
from backend.app.services.investments import to_asset_response
from backend.app.services.market import to_base
from backend.app.services.reports import breakdown_by_category, totals_by_type

T = models.Transaction
WEEKDAYS = ["pazartesi", "salı", "çarşamba", "perşembe", "cuma", "cumartesi", "pazar"]


def _lower_tr(text: str) -> str:
    """Türkçe küçük harf: 'İ' → 'i', 'I' → 'ı' (Python'un lower()'ı 'İ'yi noktalı iki harfe çevirir)."""
    return text.replace("İ", "i").replace("I", "ı").lower()


def _tl(value: float) -> str:
    return f"{fmt(round(value))[:-3]} TL"


def build(db: Session, user: models.User, limit: int = 5) -> List[schemas.Insight]:
    now = now_local()
    out: List[schemas.Insight] = []
    start, end = month_range(now.year, now.month)

    # 1) Bütçe riski
    budgets = db.query(models.Budget).filter(models.Budget.user_id == user.id, models.Budget.year == now.year,
                                             models.Budget.month == now.month).all()
    risky = []
    for b in budgets:
        r = budget_service.to_response(db, b)
        if r.status == BudgetStatus.EXCEEDED:
            risky.append((0, r))
        elif r.projected_status == BudgetStatus.EXCEEDED:
            risky.append((1, r))
    if risky:
        _, r = sorted(risky, key=lambda x: (x[0], -x[1].projected_usage_percentage))[0]
        if r.status == BudgetStatus.EXCEEDED:
            text = f"'{r.category_name}' bütçeniz aşıldı: {_tl(r.spent_amount)} / {_tl(r.limit_amount)}."
        elif r.exhaust_date:
            text = (f"'{r.category_name}' bütçeniz bu hızla {r.exhaust_date.day} {TR_MONTHS[now.month - 1]} günü biter "
                    f"(ay sonu tahmini {_tl(r.projected_spent)}).")
        else:
            text = f"'{r.category_name}' bütçeniz ay sonunda aşılabilir (tahmin {_tl(r.projected_spent)})."
        out.append(schemas.Insight(kind="budget_risk", tone="negative", title="Bütçe uyarısı", text=text, link="/butceler"))

    # 2) Kategori değişimi: bu ay (bugüne kadar) ↔ geçen ayın aynı günleri
    py, pm = shift_month(now.year, now.month, -1)
    p_start, p_end_full = month_range(py, pm)
    p_end = min(p_start + (now - start) + timedelta(seconds=1), p_end_full)
    _, this_items = breakdown_by_category(db, user.id, start, now + timedelta(seconds=1), "EXPENSE")
    _, prev_items = breakdown_by_category(db, user.id, p_start, p_end, "EXPENSE")
    prev = {i.category_name: i.total for i in prev_items}
    changes = []
    for item in this_items:
        before = prev.get(item.category_name, 0.0)
        if before >= 100 and abs(item.total - before) >= 250:
            change = (item.total - before) / before * 100
            if abs(change) >= 20:
                changes.append((change, item.category_name, item.total, before))
    if changes:
        up = [c for c in changes if c[0] > 0]
        change, name, cur, before = max(up, key=lambda c: c[0]) if up else min(changes, key=lambda c: c[0])
        more = change > 0
        out.append(schemas.Insight(
            kind="category_change", tone="negative" if more else "positive",
            title=f"{name}: %{abs(change):.0f} {'artış' if more else 'azalış'}",
            text=(f"Bu ay {_lower_tr(name)} için geçen ayın aynı dönemine göre %{abs(change):.0f} "
                  f"{'fazla' if more else 'az'} harcadınız ({_tl(cur)}, geçen ay {_tl(before)})."),
            link="/raporlar"))

    # 3) Tasarruf oranı
    totals = totals_by_type(db, user.id, start, end)
    income, expense = totals["INCOME"], totals["EXPENSE"]
    if income > 0:
        rate = (income - expense) / income * 100
        if rate >= 20:
            out.append(schemas.Insight(kind="savings", tone="positive", title=f"Tasarruf oranı %{rate:.0f}",
                                       text=f"Bu ay gelirinizin {pct(rate)} ({_tl(income - expense)}) cebinizde kaldı. Güzel gidiyor.",
                                       link="/raporlar"))
        elif rate < 0:
            out.append(schemas.Insight(kind="savings", tone="negative", title="Gider gelirden fazla",
                                       text=f"Bu ay gideriniz gelirinizi {_tl(expense - income)} aştı.", link="/islemler"))

    # 4) Hedefler
    goals = [goal_service.to_response(g) for g in
             db.query(models.FinancialGoal).filter(models.FinancialGoal.user_id == user.id).all()]
    late = [g for g in goals if g.status == GoalStatus.ACTIVE and g.on_track is False]
    close = [g for g in goals if g.status == GoalStatus.ACTIVE and g.progress_percentage >= 75]
    if late:
        g = late[0]
        out.append(schemas.Insight(
            kind="goal", tone="negative", title=f"{g.title} gecikebilir",
            text=(f"Bu hızla '{g.title}' hedefine {g.projected_completion_date.strftime('%d.%m.%Y')} tarihinde ulaşırsınız; "
                  f"son tarih {g.deadline.strftime('%d.%m.%Y')}. Ayda {_tl(g.monthly_required_saving)} ayırmanız gerekiyor."),
            link="/hedefler"))
    elif close:
        g = max(close, key=lambda x: x.progress_percentage)
        out.append(schemas.Insight(kind="goal", tone="positive", title="Hedefe çok yakınsınız",
                                   text=f"'{g.title}' hedefinin {pct(g.progress_percentage)} tamam; {_tl(g.remaining_amount)} kaldı.",
                                   link="/hedefler"))

    # 5) Portföy yoğunlaşması
    assets = [to_asset_response(a) for a in db.query(models.Asset).filter(models.Asset.user_id == user.id).all()]
    total_value = sum(a.current_value_in_base for a in assets)
    if total_value > 0 and len(assets) >= 2:
        top = max(assets, key=lambda a: a.current_value_in_base)
        share = top.current_value_in_base / total_value * 100
        if share >= 40:
            out.append(schemas.Insight(kind="concentration", tone="neutral", title=f"Yatırımların {pct(share)} tek varlıkta",
                                       text=(f"{top.name}, yatırımlarınızın {pct(share, 'acc')} oluşturuyor. "
                                             "Tek bir varlığa bu kadar bağlı olmak riski artırır."),
                                       link="/yatirimlar"))

    # 6) Haftanın en çok harcanan günü (son 90 gün)
    since = now - timedelta(days=90)
    rows = db.query(T.transaction_date, T.amount, T.currency).filter(
        T.user_id == user.id, T.transaction_type == "EXPENSE", T.transaction_date >= since).all()
    if len(rows) >= 10:
        by_day = defaultdict(float)
        for d, amount, cur in rows:
            by_day[d.weekday()] += to_base(amount, cur)
        total = sum(by_day.values())
        day, value = max(by_day.items(), key=lambda kv: kv[1])
        share = value / total * 100 if total else 0
        if share >= 20:
            out.append(schemas.Insight(kind="weekday", tone="neutral", title=f"En çok {WEEKDAYS[day]} harcıyorsunuz",
                                       text=f"Son 3 ayda harcamalarınızın {pct(share)} {WEEKDAYS[day]} günleri yapıldı.",
                                       link="/islemler"))

    # 7) Bu ayın en büyük harcaması
    biggest = db.query(T).filter(T.user_id == user.id, T.transaction_type == "EXPENSE",
                                 T.transaction_date >= start, T.transaction_date < end) \
        .order_by(T.amount.desc()).first()
    if biggest:
        out.append(schemas.Insight(kind="largest_expense", tone="neutral", title="Ayın en büyük harcaması",
                                   text=f"{biggest.description or 'Gider'}: {_tl(to_base(biggest.amount, biggest.currency))}.",
                                   link="/islemler"))
    return out[:limit]
