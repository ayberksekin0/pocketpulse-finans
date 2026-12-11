"""
Raporlar & Analiz  –  /api/reports
Kayıtlar üzerinde hesaplanan analizler (CRUD'un ötesindeki iş mantığı).
"""
import calendar
from datetime import date, datetime, time, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session, selectinload

from backend.app import models, schemas
from backend.app.config import BASE_CURRENCY
from backend.app.database import get_db
from backend.app.enums import CashTransactionType
from backend.app.exceptions import BusinessRuleError
from backend.app.routers.docs import AUTH_ERRORS, errors
from backend.app.security import get_current_user
from backend.app.services import exports as export_service
from backend.app.services import reports as report_service
from backend.app.services import transactions as tx_service
from backend.app.services.common import (
    TR_MONTHS, money, month_range, now_local, period_label, shift_month,
)

router = APIRouter(prefix="/api/reports", tags=["Raporlar & Analiz"], responses=AUTH_ERRORS)
T = models.Transaction


@router.get("/monthly", response_model=schemas.MonthlyReport, summary="Aylık gelir-gider raporu")
def monthly_report(
    year: Optional[int] = Query(None, ge=2000, le=2100, description="Boşsa içinde bulunulan yıl"),
    month: Optional[int] = Query(None, ge=1, le=12, description="Boşsa içinde bulunulan ay"),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Seçilen ay için:
    - Toplam gelir, gider, net ve **tasarruf oranı** `(gelir − gider) / gelir × 100`
    - Kategori bazında gelir ve gider dağılımı (yüzdeleriyle)
    - Önceki aya göre gider değişimi (%) ve günlük ortalama harcama
    - En yüksek 5 harcama
    """
    now = now_local()
    year, month = year or now.year, month or now.month
    start, end = month_range(year, month)

    income_total, income_items = report_service.breakdown_by_category(db, current_user.id, start, end, "INCOME")
    expense_total, expense_items = report_service.breakdown_by_category(db, current_user.id, start, end, "EXPENSE")

    py, pm = shift_month(year, month, -1)
    prev_start, prev_end = month_range(py, pm)
    prev_expense = report_service.totals_by_type(db, current_user.id, prev_start, prev_end)["EXPENSE"]

    if (year, month) == (now.year, now.month):
        days = now.day
    else:
        days = calendar.monthrange(year, month)[1]

    top = (
        db.query(T).options(selectinload(T.account), selectinload(T.category))
        .filter(T.user_id == current_user.id, T.transaction_type == "EXPENSE",
                T.transaction_date >= start, T.transaction_date < end)
        .order_by(T.amount.desc()).limit(5).all()
    )
    net = income_total - expense_total
    return schemas.MonthlyReport(
        year=year, month=month, period_label=period_label(year, month), base_currency=BASE_CURRENCY,
        total_income=income_total, total_expense=expense_total, net=money(net),
        savings_rate=round(net / income_total * 100.0, 2) if income_total > 0 else 0.0,
        daily_average_expense=money(expense_total / days) if days else 0.0,
        previous_month_expense=money(prev_expense),
        expense_change_percent=round((expense_total - prev_expense) / prev_expense * 100.0, 2) if prev_expense else None,
        income_by_category=income_items,
        expense_by_category=expense_items,
        top_expenses=[tx_service.to_response(t) for t in top],
    )


@router.get("/trend", response_model=schemas.TrendReport, summary="Son N ayın gelir-gider trendi")
def trend_report(
    months: int = Query(6, ge=1, le=24, description="Kaç ay geriye gidilsin"),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Grafik çizimi için ay ay gelir, gider ve net tutarlar (eskiden yeniye)."""
    now = now_local()
    points = []
    for delta in range(months - 1, -1, -1):
        y, m = shift_month(now.year, now.month, -delta)
        start, end = month_range(y, m)
        totals = report_service.totals_by_type(db, current_user.id, start, end)
        points.append(schemas.TrendPoint(
            year=y, month=m, label=f"{TR_MONTHS[m - 1][:3]} {y}",
            income=money(totals["INCOME"]), expense=money(totals["EXPENSE"]),
            net=money(totals["INCOME"] - totals["EXPENSE"]),
        ))
    # Ortalama yalnızca kayıt bulunan aylar üzerinden hesaplanır (boş aylar ortalamayı düşürmesin)
    active = [p for p in points if p.income or p.expense] or points
    return schemas.TrendReport(
        base_currency=BASE_CURRENCY, months=months,
        average_income=money(sum(p.income for p in active) / len(active)),
        average_expense=money(sum(p.expense for p in active) / len(active)),
        points=points,
    )


@router.get("/category-breakdown", response_model=schemas.CategoryBreakdownReport,
            summary="Tarih aralığına göre kategori dağılımı", responses=errors(400))
def category_breakdown(
    start_date: Optional[date] = Query(None, description="Boşsa 30 gün öncesi"),
    end_date: Optional[date] = Query(None, description="Boşsa bugün"),
    transaction_type: CashTransactionType = Query(CashTransactionType.EXPENSE),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Pasta grafiği için: seçilen aralıkta her kategorinin toplamı ve yüzdesi."""
    end_date = end_date or now_local().date()
    start_date = start_date or (end_date - timedelta(days=30))
    if start_date > end_date:
        raise BusinessRuleError("Başlangıç tarihi bitiş tarihinden sonra olamaz.")
    start = datetime.combine(start_date, time.min)
    end = datetime.combine(end_date + timedelta(days=1), time.min)
    total, items = report_service.breakdown_by_category(db, current_user.id, start, end, transaction_type.value)
    return schemas.CategoryBreakdownReport(
        start_date=start_date, end_date=end_date, transaction_type=transaction_type,
        base_currency=BASE_CURRENCY, total=total, items=items,
    )


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@router.get("/export/transactions.xlsx", summary="İşlemleri Excel olarak indir", response_class=Response,
            responses={200: {"content": {XLSX: {}}, "description": "Excel dosyası"}, **errors(400)})
def export_transactions_xlsx(
    start_date: Optional[date] = Query(None, description="Boşsa bu yılın başı"),
    end_date: Optional[date] = Query(None, description="Boşsa bugün (dahil)"),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """
    Seçilen aralıktaki tüm işlemler ("İşlemler" sayfası, filtrelenebilir) ve **Excel formülleriyle**
    hesaplanan "Özet" sayfası (aylık gelir/gider/net, tasarruf oranı, gider kategorisi toplamları).
    Başlangıç bitişten sonra olamaz; aralık en fazla 5 yıl → aksi halde **400**.
    """
    today_d = now_local().date()
    start_d = start_date or date(today_d.year, 1, 1)
    end_d = end_date or today_d
    if start_d > end_d:
        raise BusinessRuleError("Başlangıç tarihi bitiş tarihinden sonra olamaz.")
    if (end_d - start_d).days > 366 * 5:
        raise BusinessRuleError("Tek seferde en fazla 5 yıllık veri indirilebilir.")
    content = export_service.transactions_xlsx(
        db, current_user, datetime.combine(start_d, time.min), datetime.combine(end_d + timedelta(days=1), time.min))
    filename = f"pocketpulse-islemler-{start_d.isoformat()}-{end_d.isoformat()}.xlsx"
    return Response(content=content, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/export/monthly.pdf", summary="Aylık raporu PDF olarak indir", response_class=Response,
            responses={200: {"content": {"application/pdf": {}}, "description": "PDF dosyası"}})
def export_monthly_pdf(
    year: Optional[int] = Query(None, ge=2000, le=2100, description="Boşsa içinde bulunulan yıl"),
    month: Optional[int] = Query(None, ge=1, le=12, description="Boşsa içinde bulunulan ay"),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Gelir/gider özeti, gider dağılımı, bütçeler ve ay sonu tahmini, en büyük harcamalar ve öne çıkanlar."""
    now = now_local()
    year, month = year or now.year, month or now.month
    content = export_service.monthly_pdf(db, current_user, year, month)
    filename = f"pocketpulse-rapor-{export_service.month_slug(year, month)}.pdf"
    return Response(content=content, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'})
