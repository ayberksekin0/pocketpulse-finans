"""
Dışa Aktarma
============
  • Excel (.xlsx): seçilen tarih aralığındaki tüm işlemler + Excel formülleriyle hesaplanan özet sayfası
    (aylık gelir/gider ve kategori toplamları SUMIFS ile; Excel'de veriyi değiştirince özet de değişir).
  • PDF: aylık finans raporu (özet rakamlar, gider dağılımı, bütçeler ve ay sonu tahmini,
    en büyük harcamalar, içgörüler). Türkçe karakterler için IBM Plex yazı tipi gömülür.
"""
import io
import os
from datetime import datetime
from typing import List

from sqlalchemy.orm import Session, selectinload

from backend.app import models
from backend.app.enums import BudgetStatus
from backend.app.services import budgets as budget_service
from backend.app.services import insights as insight_service
from backend.app.services.common import TR_MONTHS, fmt, month_range, now_local, pct, period_label, shift_month
from backend.app.services.market import to_base
from backend.app.services.reports import breakdown_by_category, totals_by_type

T = models.Transaction
TYPE_LABELS = {"INCOME": "Gelir", "EXPENSE": "Gider", "TRANSFER": "Transfer", "BUY": "Yatırım alımı",
               "SELL": "Yatırım satışı"}
PETROL, PETROL_DARK, SAFFRON = "0F5562", "0C4652", "E5992B"
GAIN, LOSS, INK, MUTED, LINE, PAPER = "1F7F50", "B23D2E", "16201D", "66736E", "DCE2DF", "F4F6F5"
FONT_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static", "fonts")


# =================================================================== EXCEL
def transactions_xlsx(db: Session, user: models.User, start: datetime, end: datetime) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    rows = (db.query(T).options(selectinload(T.account), selectinload(T.category), selectinload(T.target_account),
                                selectinload(T.goal))
            .filter(T.user_id == user.id, T.transaction_date >= start, T.transaction_date < end)
            .order_by(T.transaction_date.asc(), T.id.asc()).all())

    wb = Workbook()
    ws = wb.active
    ws.title = "İşlemler"
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor=PETROL)
    thin = Border(bottom=Side(style="thin", color=LINE))
    headers = ["Tarih", "Ay", "Tür", "Açıklama", "Kategori", "Hesap", "Karşı hesap / hedef",
               "Tutar", "Para birimi", "TL karşılığı", "Nakit akışına etkisi (TL)"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font, cell.fill = head_font, head_fill
        cell.alignment = Alignment(vertical="center")
    ws.row_dimensions[1].height = 22

    for tx in rows:
        tl = round(to_base(tx.amount, tx.currency), 2)
        effect = tl if tx.transaction_type == "INCOME" else -tl if tx.transaction_type == "EXPENSE" else 0
        other = tx.target_account.name if tx.target_account else (f"Hedef: {tx.goal.title}" if tx.goal else "")
        if tx.symbol:
            other = f"{tx.symbol} × {tx.quantity:g}"
        ws.append([tx.transaction_date, tx.transaction_date.strftime("%Y-%m"), TYPE_LABELS.get(tx.transaction_type, tx.transaction_type),
                   tx.description or "", tx.category.name if tx.category else "", tx.account.name if tx.account else "",
                   other, tx.amount, tx.currency, tl, effect])
    last = ws.max_row
    for r in range(2, last + 1):
        ws.cell(r, 1).number_format = "dd.mm.yyyy hh:mm"
        for c in (8, 10, 11):
            ws.cell(r, c).number_format = '#,##0.00;[Red]-#,##0.00'
        for c in range(1, len(headers) + 1):
            ws.cell(r, c).border = thin
        effect_cell = ws.cell(r, 11)
        if isinstance(effect_cell.value, (int, float)) and effect_cell.value:
            effect_cell.font = Font(color=GAIN if effect_cell.value > 0 else LOSS)
    for i, w in enumerate([17, 9, 14, 34, 16, 20, 24, 14, 11, 15, 22], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:K{max(last, 1)}"

    # ----- Özet: Excel formülleri (veri değişirse özet de değişir)
    s = wb.create_sheet("Özet")
    s["A1"] = "PocketPulse işlem özeti"
    s["A1"].font = Font(bold=True, size=14, color=PETROL)
    s["A2"] = f"{user.full_name}, {start.strftime('%d.%m.%Y')} – {(end).strftime('%d.%m.%Y')} (hariç)"
    s["A2"].font = Font(color=MUTED)
    rng = lambda col: f"'İşlemler'!${col}$2:${col}${max(last, 2)}"  # noqa: E731

    s.append([])
    s.append(["Ay", "Gelir (TL)", "Gider (TL)", "Net (TL)", "Tasarruf oranı"])
    hdr = s.max_row
    months = sorted({tx.transaction_date.strftime("%Y-%m") for tx in rows})
    for m in months:
        r = s.max_row + 1
        s.append([m,
                  f'=SUMIFS({rng("J")},{rng("B")},A{r},{rng("C")},"Gelir")',
                  f'=SUMIFS({rng("J")},{rng("B")},A{r},{rng("C")},"Gider")',
                  f"=B{r}-C{r}", f'=IF(B{r}>0,D{r}/B{r},"")'])
    if months:
        r = s.max_row + 1
        s.append(["Toplam", f"=SUM(B{hdr + 1}:B{r - 1})", f"=SUM(C{hdr + 1}:C{r - 1})", f"=B{r}-C{r}",
                  f'=IF(B{r}>0,D{r}/B{r},"")'])
        for c in range(1, 6):
            s.cell(r, c).font = Font(bold=True)
    month_end = s.max_row

    s.append([])
    s.append(["Gider kategorisi", "Toplam (TL)", "Pay"])
    cat_hdr = s.max_row
    cats = sorted({tx.category.name for tx in rows if tx.transaction_type == "EXPENSE" and tx.category})
    first_cat = cat_hdr + 1
    for name in cats:
        r = s.max_row + 1
        s.append([name, f'=SUMIFS({rng("J")},{rng("E")},A{r},{rng("C")},"Gider")',
                  f"=IF(SUM($B${first_cat}:$B${first_cat + len(cats) - 1})>0,B{r}/SUM($B${first_cat}:$B${first_cat + len(cats) - 1}),0)"])

    for row_idx in (hdr, cat_hdr):
        for cell in s[row_idx]:
            if cell.value is not None:
                cell.font, cell.fill = head_font, head_fill
    for r in range(hdr + 1, s.max_row + 1):
        for c in (2, 3, 4):
            s.cell(r, c).number_format = '#,##0.00;[Red]-#,##0.00'
        s.cell(r, 5 if r <= month_end else 3).number_format = "0.0%"
    for col, w in zip("ABCDE", (24, 16, 16, 16, 16)):
        s.column_dimensions[col].width = w

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ===================================================================== PDF
_FONTS_READY = False


def _register_fonts() -> None:
    global _FONTS_READY
    if _FONTS_READY:
        return
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    pdfmetrics.registerFont(TTFont("Plex", os.path.join(FONT_DIR, "IBMPlexSans-Regular.ttf")))
    pdfmetrics.registerFont(TTFont("Plex-SemiBold", os.path.join(FONT_DIR, "IBMPlexSans-SemiBold.ttf")))
    pdfmetrics.registerFont(TTFont("PlexCond", os.path.join(FONT_DIR, "IBMPlexSansCondensed-SemiBold.ttf")))
    _FONTS_READY = True


def _tl(v: float) -> str:
    return f"{fmt(v)} TL"


def monthly_pdf(db: Session, user: models.User, year: int, month: int) -> bytes:
    from reportlab.graphics.shapes import Drawing, Rect, String
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    _register_fonts()
    c = lambda h: colors.HexColor("#" + h)  # noqa: E731
    start, end = month_range(year, month)
    totals = totals_by_type(db, user.id, start, end)
    income, expense = totals["INCOME"], totals["EXPENSE"]
    net = income - expense
    rate = (net / income * 100) if income > 0 else 0.0
    _, exp_items = breakdown_by_category(db, user.id, start, end, "EXPENSE")
    _, inc_items = breakdown_by_category(db, user.id, start, end, "INCOME")
    py, pm = shift_month(year, month, -1)
    prev_expense = totals_by_type(db, user.id, *month_range(py, pm))["EXPENSE"]
    budgets = [budget_service.to_response(db, b) for b in db.query(models.Budget).filter(
        models.Budget.user_id == user.id, models.Budget.year == year, models.Budget.month == month).all()]
    top = (db.query(T).options(selectinload(T.category)).filter(
        T.user_id == user.id, T.transaction_type == "EXPENSE", T.transaction_date >= start, T.transaction_date < end)
        .order_by(T.amount.desc()).limit(5).all())
    now = now_local()
    tips = insight_service.build(db, user) if (year, month) == (now.year, now.month) else []

    base = ParagraphStyle("base", fontName="Plex", fontSize=9.5, leading=13, textColor=c(INK))
    small = ParagraphStyle("small", parent=base, fontSize=8.5, textColor=c(MUTED))
    h2 = ParagraphStyle("h2", parent=base, fontName="Plex-SemiBold", fontSize=13, leading=17, spaceBefore=10, spaceAfter=6)
    right = ParagraphStyle("right", parent=base, alignment=TA_RIGHT)
    kpi_value = ParagraphStyle("kpi", parent=base, leading=23, spaceBefore=2)

    story: List = []

    # ----- Üst bant
    band = Drawing(180 * mm, 30 * mm)
    band.add(Rect(0, 0, 180 * mm, 30 * mm, fillColor=c(PETROL_DARK), strokeColor=None, rx=4 * mm, ry=4 * mm))
    band.add(String(8 * mm, 19 * mm, "PocketPulse", fontName="Plex-SemiBold", fontSize=15, fillColor=colors.white))
    band.add(String(8 * mm, 11 * mm, f"Aylık finans raporu: {period_label(year, month)}", fontName="Plex",
                    fontSize=10.5, fillColor=c("CFE3E6")))
    band.add(String(8 * mm, 5 * mm, f"{user.full_name}, oluşturulma {now.strftime('%d.%m.%Y %H:%M')}",
                    fontName="Plex", fontSize=8, fillColor=c("A3C9CF")))
    story += [band, Spacer(1, 6 * mm)]

    # ----- Özet kutuları
    def kpi(label, value, color=INK, sub=""):
        return [Paragraph(label, small),
                Paragraph(f'<font name="PlexCond" size="17" color="#{color}">{value}</font>', kpi_value),
                Paragraph(sub, small)]
    if prev_expense > 0:
        diff = (expense - prev_expense) / prev_expense * 100
        change = f"Önceki aya göre {'+' if diff > 0 else '−' if diff < 0 else ''}%{abs(diff):.1f}".replace(".", ",")
    else:
        change = "Önceki ay verisi yok"
    kpis = Table([[kpi("Gelir", _tl(income), GAIN), kpi("Gider", _tl(expense), LOSS, change),
                   kpi("Net", _tl(net), GAIN if net >= 0 else LOSS), kpi("Tasarruf oranı", f"%{rate:.1f}".replace(".", ","))]],
                 colWidths=[45 * mm] * 4)
    kpis.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), c(PAPER)), ("BOX", (0, 0), (-1, -1), 0.6, c(LINE)),
                              ("INNERGRID", (0, 0), (-1, -1), 0.6, c(LINE)), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                              ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 7)]))
    story.append(kpis)

    # ----- Paranın akışı (gider dağılımı, yatay çubuklar)
    story.append(Paragraph("Paranız nereye gitti?", h2))
    if exp_items:
        max_total = max(i.total for i in exp_items)
        rows_d = Drawing(180 * mm, (len(exp_items) * 7 + 2) * mm)
        for idx, item in enumerate(exp_items):
            y = (len(exp_items) - idx - 1) * 7 * mm + 2 * mm
            rows_d.add(String(0, y + 1.2 * mm, item.category_name[:22], fontName="Plex", fontSize=9, fillColor=c(INK)))
            width = max(1.5 * mm, (item.total / max_total) * 92 * mm)
            rows_d.add(Rect(42 * mm, y, 92 * mm, 4.4 * mm, fillColor=c(PAPER), strokeColor=None, rx=1.5 * mm, ry=1.5 * mm))
            rows_d.add(Rect(42 * mm, y, width, 4.4 * mm, fillColor=c(item.color.lstrip("#")) if item.color else c(PETROL),
                            strokeColor=None, rx=1.5 * mm, ry=1.5 * mm))
            pct_text = f"%{item.percentage:.1f}".replace(".", ",")
            rows_d.add(String(180 * mm, y + 1.2 * mm, f"{_tl(item.total)}   {pct_text}",
                              fontName="PlexCond", fontSize=9, fillColor=c(INK), textAnchor="end"))
        story.append(rows_d)
        if income > 0:
            story.append(Spacer(1, 2 * mm))
            story.append(Paragraph(
                f"Gelirinizin {pct(min(expense / income * 100, 999))} harcandı, "
                f"{pct(max(rate, 0)) + ' birikime kaldı' if net >= 0 else _tl(-net) + ' açık verildi'}.", small))
    else:
        story.append(Paragraph("Bu ay gider kaydı yok.", small))

    if inc_items:
        story.append(Paragraph("Gelir kaynakları", h2))
        t = Table([[Paragraph(i.category_name, base), Paragraph(_tl(i.total), right),
                    Paragraph(f"%{i.percentage:.1f}".replace(".", ","), right)] for i in inc_items],
                  colWidths=[110 * mm, 45 * mm, 25 * mm])
        t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.5, c(LINE)), ("TOPPADDING", (0, 0), (-1, -1), 4)]))
        story.append(t)

    # ----- Bütçeler
    if budgets:
        story.append(Paragraph("Bütçeler ve ay sonu tahmini", h2))
        data = [[Paragraph(x, small) for x in ("Kategori", "Harcanan / limit", "Kullanım", "Durum")]]
        status_tr = {BudgetStatus.NORMAL: ("Normal", GAIN), BudgetStatus.WARNING: ("Uyarı", "C67E18"),
                     BudgetStatus.EXCEEDED: ("Aşıldı", LOSS)}
        for b in budgets:
            label, col = status_tr[b.status]
            data.append([Paragraph(b.category_name, base),
                         Paragraph(f"{_tl(b.spent_amount)} / {_tl(b.limit_amount)}", right),
                         Paragraph(f"%{b.usage_percentage:.0f}", right),
                         Paragraph(f'<font color="#{col}">{label}</font><br/><font size="7.5" color="#{MUTED}">{b.forecast_message}</font>', base)])
        t = Table(data, colWidths=[38 * mm, 52 * mm, 20 * mm, 70 * mm])
        t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.5, c(LINE)), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        story.append(t)

    # ----- En büyük harcamalar
    if top:
        story.append(Paragraph("En büyük 5 harcama", h2))
        t = Table([[Paragraph(tx.transaction_date.strftime("%d.%m.%Y"), small), Paragraph(tx.description or "-", base),
                    Paragraph(tx.category.name if tx.category else "", small),
                    Paragraph(f'<font color="#{LOSS}">−{fmt(to_base(tx.amount, tx.currency))} TL</font>', right)] for tx in top],
                  colWidths=[24 * mm, 82 * mm, 34 * mm, 40 * mm])
        t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.5, c(LINE)), ("TOPPADDING", (0, 0), (-1, -1), 4)]))
        story.append(t)

    # ----- İçgörüler
    if tips:
        story.append(Paragraph("Öne çıkanlar", h2))
        tone_col = {"positive": GAIN, "negative": LOSS, "neutral": PETROL}
        for tip in tips:
            story.append(Paragraph(f'<font color="#{tone_col.get(tip.tone, PETROL)}">●</font>  <b>{tip.title}.</b> {tip.text}', base))
            story.append(Spacer(1, 1.5 * mm))

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Plex", 7.5)
        canvas.setFillColor(c(MUTED))
        canvas.drawString(15 * mm, 10 * mm, "PocketPulse ile oluşturuldu. Tutarlar Türk lirası karşılığıdır.")
        canvas.drawRightString(195 * mm, 10 * mm, f"Sayfa {doc.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm,
                            bottomMargin=18 * mm, title=f"PocketPulse {period_label(year, month)} raporu",
                            author=user.full_name)
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def month_slug(year: int, month: int) -> str:
    ascii_months = ["ocak", "subat", "mart", "nisan", "mayis", "haziran", "temmuz", "agustos", "eylul", "ekim",
                    "kasim", "aralik"]
    return f"{year}-{month:02d}-{ascii_months[month - 1]}"


__all__ = ["transactions_xlsx", "monthly_pdf", "month_slug", "TR_MONTHS"]
