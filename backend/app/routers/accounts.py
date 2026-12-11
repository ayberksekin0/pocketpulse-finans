"""
Hesap (Cüzdan) Uç Noktaları  –  /api/accounts
Bakiye kuralları için bkz. services/accounts.py
"""
from typing import List

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app import models, schemas
from backend.app.database import get_db
from backend.app.enums import AccountType
from backend.app.exceptions import BusinessRuleError, ConflictError
from backend.app.routers.docs import AUTH_ERRORS, errors
from backend.app.security import get_current_user
from backend.app.services import accounts as account_service
from backend.app.services import transactions as tx_service
from backend.app.services.common import normalize_tx_date

router = APIRouter(prefix="/api/accounts", tags=["Hesaplar"], responses=AUTH_ERRORS)


def _ensure_unique_name(db: Session, user: models.User, name: str, exclude_id: int = None):
    q = db.query(models.Account).filter(
        models.Account.user_id == user.id, func.lower(models.Account.name) == name.lower()
    )
    if exclude_id is not None:
        q = q.filter(models.Account.id != exclude_id)
    if q.first():
        raise ConflictError(f"'{name}' adında bir hesabınız zaten mevcut.")


def _apply_changes(db: Session, user: models.User, account: models.Account, changes: dict) -> None:
    """PUT ve PATCH için ortak güncelleme mantığı (iş kuralları dahil)."""
    changes = {k: (v.value if hasattr(v, "value") else v) for k, v in changes.items()}

    if "name" in changes and changes["name"].lower() != account.name.lower():
        _ensure_unique_name(db, user, changes["name"], exclude_id=account.id)

    if "currency" in changes and changes["currency"] != account.currency:
        if account_service.transaction_count(db, account) > 0:
            raise BusinessRuleError("İşlem geçmişi olan bir hesabın para birimi değiştirilemez.")

    new_type = changes.get("account_type", account.account_type)
    if new_type != AccountType.CREDIT_CARD.value:
        if changes.get("credit_limit", 0) > 0:
            raise BusinessRuleError("Kredi limiti yalnızca CREDIT_CARD türündeki hesaplar için tanımlanabilir.")
        changes["credit_limit"] = 0.0
        if changes.get("opening_balance", account.opening_balance) < 0:
            raise BusinessRuleError("Kredi kartı dışındaki hesapların açılış bakiyesi negatif olamaz.")

    for key, value in changes.items():
        setattr(account, key, value)

    # Örn. kredi limitini mevcut borcun altına düşürmek veya açılış bakiyesini azaltmak
    account_service.ensure_balance_allowed(db, account)


@router.get("", response_model=List[schemas.AccountResponse], summary="Hesaplarımı listele")
def list_accounts(
    include_archived: bool = Query(False, description="Arşivlenmiş hesaplar da listelensin mi?"),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """Her hesap için **güncel bakiye**, harcanabilir tutar ve TRY karşılığı hesaplanarak döner."""
    q = db.query(models.Account).filter(models.Account.user_id == current_user.id)
    if not include_archived:
        q = q.filter(models.Account.is_archived.is_(False))
    movements = account_service.movement_map(db, current_user.id)
    return [account_service.to_response(db, a, movements) for a in q.order_by(models.Account.id).all()]


@router.post("", response_model=schemas.AccountResponse, status_code=status.HTTP_201_CREATED,
             summary="Yeni hesap oluştur", responses=errors(409))
def create_account(data: schemas.AccountCreate, db: Session = Depends(get_db),
                   current_user: models.User = Depends(get_current_user)):
    """
    Hesap türleri: `CASH`, `BANK`, `SAVINGS`, `CREDIT_CARD`.
    - Aynı isimde ikinci hesap açılamaz → **409**
    - Kredi limiti yalnızca `CREDIT_CARD` için girilebilir → **422**
    """
    _ensure_unique_name(db, current_user, data.name)
    account = models.Account(
        user_id=current_user.id,
        name=data.name,
        account_type=data.account_type.value,
        currency=data.currency.value,
        opening_balance=data.opening_balance,
        credit_limit=data.credit_limit,
        description=data.description,
    )
    db.add(account)
    db.commit()
    db.refresh(account)
    return account_service.to_response(db, account)


@router.post("/transfer", response_model=schemas.TransactionResponse, status_code=status.HTTP_201_CREATED,
             summary="Hesaplar arası para transferi", responses=errors(400, 404))
def transfer_between_accounts(data: schemas.TransferCreate, db: Session = Depends(get_db),
                              current_user: models.User = Depends(get_current_user)):
    """
    Bir hesabınızdan diğerine para aktarır (ör. bankadan nakit çekim, kredi kartı borcu ödeme).

    İş kuralları (**400**):
    - Kaynak ve hedef hesap aynı olamaz
    - İki hesabın para birimi aynı olmalıdır
    - Kaynak hesapta yeterli bakiye olmalıdır
    - Arşivlenmiş hesaplarla işlem yapılamaz
    """
    if data.from_account_id == data.to_account_id:
        raise BusinessRuleError("Kaynak ve hedef hesap aynı olamaz.")
    source = account_service.get_account_for_user(db, current_user, data.from_account_id, for_new_transaction=True)
    target = account_service.get_account_for_user(db, current_user, data.to_account_id, for_new_transaction=True)
    if source.currency != target.currency:
        raise BusinessRuleError(
            f"Farklı para birimli hesaplar arasında transfer yapılamaz ({source.currency} → {target.currency})."
        )
    tx = models.Transaction(
        user_id=current_user.id,
        transaction_type="TRANSFER",
        account_id=source.id,
        target_account_id=target.id,
        amount=data.amount,
        currency=source.currency,
        transaction_date=normalize_tx_date(data.transaction_date),
        description=data.description or f"{source.name} → {target.name} transferi",
    )
    db.add(tx)
    account_service.ensure_balance_allowed(db, source)
    db.commit()
    db.refresh(tx)
    return tx_service.to_response(tx)


@router.get("/{account_id}", response_model=schemas.AccountResponse, summary="Hesap detayı",
            responses=errors(404))
def get_account(account_id: int, db: Session = Depends(get_db),
                current_user: models.User = Depends(get_current_user)):
    account = account_service.get_account_for_user(db, current_user, account_id)
    return account_service.to_response(db, account)


@router.put("/{account_id}", response_model=schemas.AccountResponse,
            summary="Hesabı tamamen güncelle (PUT)", responses=errors(400, 404, 409))
def replace_account(account_id: int, data: schemas.AccountReplace, db: Session = Depends(get_db),
                    current_user: models.User = Depends(get_current_user)):
    """Tüm alanlar gönderilmelidir. İşlem geçmişi olan hesabın para birimi değiştirilemez (**400**)."""
    account = account_service.get_account_for_user(db, current_user, account_id)
    _apply_changes(db, current_user, account, data.model_dump())
    db.commit()
    db.refresh(account)
    return account_service.to_response(db, account)


@router.patch("/{account_id}", response_model=schemas.AccountResponse,
              summary="Hesabı kısmen güncelle (PATCH) / arşivle", responses=errors(400, 404, 409))
def update_account(account_id: int, data: schemas.AccountUpdate, db: Session = Depends(get_db),
                   current_user: models.User = Depends(get_current_user)):
    """Yalnızca gönderilen alanlar değişir. `{"is_archived": true}` ile hesap arşivlenir."""
    account = account_service.get_account_for_user(db, current_user, account_id)
    _apply_changes(db, current_user, account, data.model_dump(exclude_unset=True, exclude_none=True))
    db.commit()
    db.refresh(account)
    return account_service.to_response(db, account)


@router.delete("/{account_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Hesabı sil",
               responses=errors(404, 409))
def delete_account(account_id: int, db: Session = Depends(get_db),
                   current_user: models.User = Depends(get_current_user)):
    """
    İşlem geçmişi olan hesap silinemez (**409**) – finansal kayıtların bütünlüğü korunur.
    Bunun yerine `PATCH {"is_archived": true}` ile arşivlenebilir.
    """
    account = account_service.get_account_for_user(db, current_user, account_id)
    count = account_service.transaction_count(db, account)
    if count > 0:
        raise ConflictError(
            f"'{account.name}' hesabına bağlı {count} işlem bulunduğu için silinemez. "
            "Hesabı arşivleyebilirsiniz (PATCH is_archived=true)."
        )
    db.delete(account)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
