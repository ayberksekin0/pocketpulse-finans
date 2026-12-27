"""
Yatırım Varlığı Uç Noktaları  –  /api/assets
Alım (POST /api/assets) ve satış (POST /api/assets/{id}/sell) işlemleri otomatik olarak
işlem defterine BUY / SELL kaydı ekler.
"""
import math
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from backend.app import models, schemas
from backend.app.database import get_db
from backend.app.enums import AssetType
from backend.app.exceptions import BusinessRuleError, NotFoundError
from backend.app.routers.docs import AUTH_ERRORS, errors
from backend.app.security import get_current_user
from backend.app.services import accounts as account_service
from backend.app.services import transactions as tx_service
from backend.app.services.common import get_owned_or_404, money, now_local
from backend.app.services.investments import to_asset_response
from backend.app.services.market import get_quote, get_rate_to_base

router = APIRouter(prefix="/api/assets", tags=["Yatırım Varlıkları"], responses=AUTH_ERRORS)

EPSILON = 1e-9
# Hisse senedi ve yatırım fonu payı tam adet alınıp satılır; altın, döviz ve kripto küsuratlı olabilir.
WHOLE_UNIT_TYPES = {"STOCK", "FUND"}


def _try_rate(currency: str) -> float:
    try:
        return get_rate_to_base(currency)
    except ValueError:
        raise BusinessRuleError(f"{currency} için güncel kur alınamadı; lütfen adet girin.")


def _quantity_for_amount(amount_try: float, unit_price: float, currency: str, asset_type: str) -> float:
    """TL tutarını adede çevirir. Tam adet türlerinde aşağı yuvarlar (artan para kullanılmaz)."""
    unit_try = unit_price * _try_rate(currency)
    raw = amount_try / unit_try
    if asset_type in WHOLE_UNIT_TYPES:
        qty = float(math.floor(raw + 1e-9))
        if qty < 1:
            raise BusinessRuleError(
                f"{tl(amount_try)} ile 1 adet bile alınamaz; 1 adetin fiyatı yaklaşık {tl(unit_try)}.")
        return qty
    return round(raw, 8)


def qty_text(value: float) -> str:
    """Adedi Türkçe biçimde yazar: 3776 → '3.776', 0.00142741 → '0,00142741'."""
    whole, _, frac = f"{value:.8f}".rstrip("0").rstrip(".").partition(".")
    whole = f"{int(whole):,}".replace(",", ".")
    return f"{whole},{frac}" if frac else whole


def tl(value: float) -> str:
    text = f"{value:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{text} TL"


def _get_asset(db: Session, user: models.User, asset_id: int) -> models.Asset:
    return get_owned_or_404(db, models.Asset, asset_id, user, "Varlık")


def _payment_account(db: Session, user: models.User, account_id: Optional[int], currency: str):
    if account_id is None:
        return None
    account = account_service.get_account_for_user(db, user, account_id, for_new_transaction=True)
    if account.currency != currency:
        raise BusinessRuleError(
            f"Bu varlık {currency} cinsindendir; ödeme/tahsilat yalnızca {currency} hesabından yapılabilir "
            f"('{account.name}' hesabı {account.currency})."
        )
    return account


@router.get("", response_model=List[schemas.AssetResponse], summary="Tüm varlıklarımı listele")
def list_assets(
    portfolio_id: Optional[int] = Query(None),
    asset_type: Optional[AssetType] = Query(None),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    q = db.query(models.Asset).filter(models.Asset.user_id == current_user.id)
    if portfolio_id is not None:
        q = q.filter(models.Asset.portfolio_id == portfolio_id)
    if asset_type is not None:
        q = q.filter(models.Asset.asset_type == asset_type.value)
    return [to_asset_response(a) for a in q.order_by(models.Asset.id).all()]


@router.post("", response_model=schemas.AssetTradeResponse, status_code=status.HTTP_201_CREATED,
             summary="Varlık satın al (portföye ekle)", responses=errors(400, 404))
def buy_asset(data: schemas.AssetBuy, db: Session = Depends(get_db),
              current_user: models.User = Depends(get_current_user)):
    """
    Portföye varlık ekler. **Fiyat girilmezse canlı piyasa fiyatı kullanılır.**

    İş kuralları:
    - Sembol piyasada bulunamazsa → **404**
    - Portföyde aynı sembol varsa yeni satır açılmaz; **ağırlıklı ortalama maliyet** güncellenir:
      `yeni_ort = (Q_eski × P_eski + Q_yeni × P_yeni) / (Q_eski + Q_yeni)`
    - İşlem defterine otomatik **BUY** kaydı düşülür
    - `account_id` verilirse tutar o hesaptan düşülür (aynı para birimi ve yeterli bakiye gerekir → **400**)
    - Adet yerine `amount_try` (TL tutarı) verilebilir: adet = tutar ÷ (birim fiyat × kur). Hisse ve fonlarda
      tam adete aşağı yuvarlanır; tutar 1 adete yetmezse → **400**. İkisi birden ya da hiçbiri verilmezse → **422**
    """
    portfolio = get_owned_or_404(db, models.Portfolio, data.portfolio_id, current_user, "Portföy")
    quote = get_quote(data.symbol)
    if quote is None:
        raise NotFoundError(f"'{data.symbol.upper()}' sembolü için piyasa verisi")

    symbol, currency = quote["symbol"], quote["currency"]
    unit_price = data.unit_price or float(quote["price"])
    account = _payment_account(db, current_user, data.account_id, currency)
    quantity = data.quantity
    if quantity is None:  # adet yerine TL tutarı girildi
        quantity = _quantity_for_amount(data.amount_try, unit_price, currency, quote["asset_type"])

    asset = db.query(models.Asset).filter(
        models.Asset.portfolio_id == portfolio.id, models.Asset.symbol == symbol
    ).first()
    if asset:
        total_qty = asset.quantity + quantity
        asset.average_buy_price = (asset.quantity * asset.average_buy_price + quantity * unit_price) / total_qty
        asset.quantity = round(total_qty, 8)
        if data.name:
            asset.name = data.name
        detail = f"{asset.name}: {qty_text(quantity)} adet eklendi; ortalama maliyet güncellendi."
    else:
        asset = models.Asset(
            portfolio_id=portfolio.id, user_id=current_user.id, symbol=symbol,
            name=(data.name or quote["name"])[:100], asset_type=quote["asset_type"], currency=currency,
            quantity=quantity, average_buy_price=unit_price,
        )
        db.add(asset)
        detail = f"{asset.name} portföye eklendi ({qty_text(quantity)} adet)."

    tx = models.Transaction(
        user_id=current_user.id, transaction_type="BUY", portfolio_id=portfolio.id,
        account_id=account.id if account else None, symbol=symbol, quantity=quantity,
        unit_price=unit_price, amount=money(quantity * unit_price), currency=currency,
        transaction_date=now_local(), description=f"{asset.name} ({symbol}) alımı",
    )
    if data.amount_try is not None:
        spent = quantity * unit_price * _try_rate(currency)
        detail += f" {tl(data.amount_try)} için {qty_text(quantity)} adet alındı; ödenen tutar {tl(spent)}."
    db.add(tx)
    if account is not None:
        account_service.ensure_balance_allowed(db, account)
    db.commit()
    db.refresh(asset)
    db.refresh(tx)
    return {
        "detail": detail,
        "transaction": tx_service.to_response(tx),
        "asset": to_asset_response(asset),
        "remaining_quantity": asset.quantity,
        "asset_closed": False,
    }


@router.get("/{asset_id}", response_model=schemas.AssetResponse, summary="Varlık detayı (canlı değer)",
            responses=errors(404))
def get_asset(asset_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return to_asset_response(_get_asset(db, current_user, asset_id))


@router.patch("/{asset_id}", response_model=schemas.AssetResponse, summary="Varlık adını / türünü düzelt",
              responses=errors(404))
def update_asset(asset_id: int, data: schemas.AssetUpdate, db: Session = Depends(get_db),
                 current_user: models.User = Depends(get_current_user)):
    """Miktar ve maliyet yalnızca alım/satım işlemleriyle değişir; burada sadece görünen bilgiler düzeltilir."""
    asset = _get_asset(db, current_user, asset_id)
    if data.name is not None:
        asset.name = data.name
    if data.asset_type is not None:
        asset.asset_type = data.asset_type.value
    db.commit()
    db.refresh(asset)
    return to_asset_response(asset)


@router.post("/{asset_id}/sell", response_model=schemas.AssetTradeResponse, summary="Varlık sat",
             responses=errors(400, 404))
def sell_asset(asset_id: int, data: schemas.AssetSell, db: Session = Depends(get_db),
               current_user: models.User = Depends(get_current_user)):
    """
    Varlığın bir kısmını veya tamamını satar. **Fiyat girilmezse canlı piyasa fiyatı kullanılır.**
    - Eldeki miktardan fazlası satılamaz → **400**
    - Gerçekleşen kâr/zarar: `(satış fiyatı − ortalama maliyet) × satılan miktar`
    - Tamamı satılırsa varlık portföyden kaldırılır
    - `account_id` verilirse satış tutarı o hesaba eklenir
    - Adet yerine `amount_try` (TL tutarı) verilebilir; hisse ve fonlarda tam adete aşağı yuvarlanır.
      Tutar eldekinin değerini aşarsa → **400**
    """
    asset = _get_asset(db, current_user, asset_id)
    unit_price = data.unit_price
    if unit_price is None:
        quote = get_quote(asset.symbol)
        if quote is None:
            raise BusinessRuleError("Güncel fiyat alınamadı; lütfen satış fiyatını (unit_price) girin.")
        unit_price = float(quote["price"])
    quantity = data.quantity
    if quantity is None:  # adet yerine TL tutarı girildi
        value = asset.quantity * unit_price * _try_rate(asset.currency)
        if value * 0.995 <= data.amount_try <= value * 1.005:
            quantity = asset.quantity  # tutar eldekinin değerine eşitse (yuvarlama payıyla) tamamı satılır
        else:
            quantity = _quantity_for_amount(data.amount_try, unit_price, asset.currency, asset.asset_type)
        if quantity > asset.quantity + EPSILON:
            raise BusinessRuleError(
                f"Elinizdeki {qty_text(asset.quantity)} adet {asset.name} bugün yaklaşık {tl(value)} ediyor; "
                f"en fazla bu kadar satabilirsiniz.")
    if quantity > asset.quantity + EPSILON:
        raise BusinessRuleError(
            f"Yetersiz miktar: portföyünüzde {asset.quantity:g} adet {asset.symbol} var, {quantity:g} adet satılamaz."
        )
    account = _payment_account(db, current_user, data.account_id, asset.currency)

    realized = (unit_price - asset.average_buy_price) * quantity
    tx = models.Transaction(
        user_id=current_user.id, transaction_type="SELL", portfolio_id=asset.portfolio_id,
        account_id=account.id if account else None, symbol=asset.symbol, quantity=quantity,
        unit_price=unit_price, amount=money(quantity * unit_price), currency=asset.currency,
        transaction_date=now_local(), description=data.description or f"{asset.name} ({asset.symbol}) satışı",
    )
    db.add(tx)
    remaining = round(asset.quantity - quantity, 8)
    closed = remaining <= EPSILON
    if closed:
        db.delete(asset)
    else:
        asset.quantity = remaining
    db.commit()
    db.refresh(tx)
    if not closed:
        db.refresh(asset)
    return {
        "detail": "Varlığın tamamı satıldı ve portföyden kaldırıldı." if closed else "Satış işlemi gerçekleşti.",
        "transaction": tx_service.to_response(tx),
        "asset": None if closed else to_asset_response(asset),
        "realized_pnl": money(realized),
        "remaining_quantity": 0.0 if closed else remaining,
        "asset_closed": closed,
    }


@router.delete("/{asset_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Varlığı kaldır (satış kaydı oluşturmaz)",
               responses=errors(404))
def delete_asset(asset_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    """Yanlış girilmiş bir varlığı kaldırmak içindir. Gerçek satış için **/sell** kullanılmalıdır."""
    asset = _get_asset(db, current_user, asset_id)
    db.delete(asset)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
