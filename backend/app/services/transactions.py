"""İşlem (Transaction) kayıtlarını API yanıtına dönüştüren yardımcılar."""
from typing import List, Optional

from backend.app import models, schemas
from backend.app.services.common import money


def to_response(tx: models.Transaction, warnings: Optional[List[str]] = None) -> schemas.TransactionResponse:
    return schemas.TransactionResponse(
        id=tx.id,
        transaction_type=tx.transaction_type,
        amount=money(tx.amount),
        currency=tx.currency,
        transaction_date=tx.transaction_date,
        description=tx.description,
        account_id=tx.account_id,
        account_name=tx.account.name if tx.account else None,
        target_account_id=tx.target_account_id,
        target_account_name=tx.target_account.name if tx.target_account else None,
        category_id=tx.category_id,
        category_name=tx.category.name if tx.category else None,
        goal_id=tx.goal_id,
        goal_title=tx.goal.title if tx.goal else None,
        portfolio_id=tx.portfolio_id,
        symbol=tx.symbol,
        quantity=tx.quantity,
        unit_price=tx.unit_price,
        created_at=tx.created_at,
        warnings=warnings or [],
    )
