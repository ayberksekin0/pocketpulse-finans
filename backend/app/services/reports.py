"""
Raporlama Hesaplamaları
=======================
Tüm tutarlar güncel kurla TRY'ye çevrilerek toplanır.
"""
from datetime import datetime
from typing import Dict, List, Tuple

from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app import models, schemas
from backend.app.services.common import money
from backend.app.services.market import to_base

T = models.Transaction
C = models.Category


def totals_by_type(db: Session, user_id: int, start: datetime, end: datetime) -> Dict[str, float]:
    """Verilen aralıkta işlem türü bazında TRY toplamları: {'INCOME': ..., 'EXPENSE': ...}"""
    rows = (
        db.query(T.transaction_type, T.currency, func.coalesce(func.sum(T.amount), 0.0))
        .filter(T.user_id == user_id, T.transaction_date >= start, T.transaction_date < end)
        .group_by(T.transaction_type, T.currency)
        .all()
    )
    result: Dict[str, float] = {"INCOME": 0.0, "EXPENSE": 0.0, "TRANSFER": 0.0, "BUY": 0.0, "SELL": 0.0}
    for tx_type, currency, total in rows:
        result[tx_type] = result.get(tx_type, 0.0) + to_base(float(total), currency)
    return result


def breakdown_by_category(db: Session, user_id: int, start: datetime, end: datetime,
                          tx_type: str) -> Tuple[float, List[schemas.CategoryBreakdownItem]]:
    rows = (
        db.query(C.id, C.name, C.color, T.currency, func.sum(T.amount), func.count(T.id))
        .join(C, C.id == T.category_id)
        .filter(T.user_id == user_id, T.transaction_type == tx_type,
                T.transaction_date >= start, T.transaction_date < end)
        .group_by(C.id, C.name, C.color, T.currency)
        .all()
    )
    grouped: Dict[int, dict] = {}
    for cid, name, color, currency, total, count in rows:
        g = grouped.setdefault(cid, {"category_id": cid, "category_name": name, "color": color,
                                     "total": 0.0, "transaction_count": 0})
        g["total"] += to_base(float(total), currency)
        g["transaction_count"] += count
    grand_total = sum(g["total"] for g in grouped.values())
    items = [
        schemas.CategoryBreakdownItem(
            **{**g, "total": money(g["total"])},
            percentage=round(g["total"] / grand_total * 100.0, 2) if grand_total else 0.0,
        )
        for g in sorted(grouped.values(), key=lambda x: x["total"], reverse=True)
    ]
    return money(grand_total), items
