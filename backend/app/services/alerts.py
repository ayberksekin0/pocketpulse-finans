"""
Fiyat Alarmı İş Kuralları
=========================
  • Alarm yalnızca piyasada bulunan bir sembol için kurulabilir (yoksa 404).
  • "Üstüne çıkınca" (ABOVE) alarmının hedefi güncel fiyatın ÜSTÜNDE,
    "altına inince" (BELOW) alarmının hedefi güncel fiyatın ALTINDA olmalıdır;
    aksi halde alarm kurulduğu anda tetiklenirdi → 400.
  • Aynı sembol + koşul + hedef fiyatla ikinci aktif alarm kurulamaz → 409.
  • Bir kullanıcı en fazla 30 alarm kurabilir → 400.
  • Arka plan görevi fiyatlar yenilendikçe alarmları kontrol eder; koşul gerçekleşince
    alarm "TRIGGERED" olur, tetiklendiği fiyat ve zaman kaydedilir, kullanıcıya bildirim gösterilir.
  • Tetiklenen ya da durdurulan alarm yeniden başlatılırken kurallar tekrar kontrol edilir.
"""
import logging
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from backend.app import models, schemas
from backend.app.enums import AlertCondition, AlertStatus
from backend.app.exceptions import BusinessRuleError, ConflictError, NotFoundError
from backend.app.services.common import now_local
from backend.app.services.market import get_quote

logger = logging.getLogger("pocketpulse.alerts")
MAX_ALERTS_PER_USER = 30


def _fmt_price(value: float, currency: str) -> str:
    decimals = 4 if abs(value) < 10 else 2
    text = f"{value:,.{decimals}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return f"{text} {currency}"


def status_of(alert: models.PriceAlert) -> AlertStatus:
    if alert.triggered_at is not None:
        return AlertStatus.TRIGGERED
    return AlertStatus.ACTIVE if alert.is_active else AlertStatus.PAUSED


def condition_met(condition: str, price: float, target: float) -> bool:
    return price >= target if condition == AlertCondition.ABOVE.value else price <= target


def to_response(alert: models.PriceAlert, quotes: Optional[Dict[str, dict]] = None) -> schemas.AlertResponse:
    quote = (quotes or {}).get(alert.symbol) or get_quote(alert.symbol, allow_fetch=False)
    current = float(quote["price"]) if quote else None
    distance = round((alert.target_price - current) / current * 100.0, 2) if current else None
    status = status_of(alert)
    direction = "üstüne çıkınca" if alert.condition == AlertCondition.ABOVE.value else "altına inince"
    if status == AlertStatus.TRIGGERED:
        message = (f"{alert.name} {_fmt_price(alert.triggered_price or 0, alert.currency)} oldu; "
                   f"hedefiniz {_fmt_price(alert.target_price, alert.currency)} idi.")
    elif status == AlertStatus.PAUSED:
        message = "Alarm durduruldu."
    else:
        message = f"{alert.name} {_fmt_price(alert.target_price, alert.currency)} {direction} haber verilecek."
    return schemas.AlertResponse(
        id=alert.id, symbol=alert.symbol, name=alert.name, currency=alert.currency,
        condition=AlertCondition(alert.condition), target_price=alert.target_price,
        price_at_creation=alert.price_at_creation, current_price=current, distance_percent=distance,
        status=status, note=alert.note, triggered_at=alert.triggered_at, triggered_price=alert.triggered_price,
        seen=alert.seen, created_at=alert.created_at, message=message,
    )


def _validate_target(condition: str, target: float, quote: dict) -> None:
    price = float(quote["price"])
    cur = quote["currency"]
    if condition == AlertCondition.ABOVE.value and target <= price:
        raise BusinessRuleError(
            f"'Üstüne çıkınca' alarmının hedefi güncel fiyattan ({_fmt_price(price, cur)}) yüksek olmalıdır.")
    if condition == AlertCondition.BELOW.value and target >= price:
        raise BusinessRuleError(
            f"'Altına inince' alarmının hedefi güncel fiyattan ({_fmt_price(price, cur)}) düşük olmalıdır.")


def _quote_or_404(symbol: str) -> dict:
    quote = get_quote(symbol)
    if quote is None:
        raise NotFoundError(f"'{symbol.upper()}' sembolü için piyasa verisi")
    return quote


def create(db: Session, user: models.User, data: schemas.AlertCreate) -> models.PriceAlert:
    count = db.query(models.PriceAlert).filter(models.PriceAlert.user_id == user.id).count()
    if count >= MAX_ALERTS_PER_USER:
        raise BusinessRuleError(f"En fazla {MAX_ALERTS_PER_USER} alarm kurabilirsiniz. Eski alarmları silebilirsiniz.")
    quote = _quote_or_404(data.symbol)
    symbol = quote["symbol"]  # "dolar" → USDTRY=X, "thyao" → THYAO.IS
    _validate_target(data.condition.value, data.target_price, quote)
    duplicate = db.query(models.PriceAlert).filter(
        models.PriceAlert.user_id == user.id, models.PriceAlert.symbol == symbol,
        models.PriceAlert.condition == data.condition.value, models.PriceAlert.target_price == data.target_price,
        models.PriceAlert.triggered_at.is_(None),
    ).first()
    if duplicate:
        raise ConflictError("Bu sembol için aynı hedef fiyatla bir alarmınız zaten var.")
    alert = models.PriceAlert(
        user_id=user.id, symbol=symbol, name=str(quote["name"])[:120], currency=quote["currency"],
        condition=data.condition.value, target_price=data.target_price, price_at_creation=float(quote["price"]),
        note=data.note or None, is_active=True,
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return alert


def update(db: Session, alert: models.PriceAlert, data: schemas.AlertUpdate) -> models.PriceAlert:
    fields = data.model_dump(exclude_unset=True)
    if "note" in fields:
        alert.note = fields["note"] or None
    condition = fields.get("condition", alert.condition)
    condition = condition.value if isinstance(condition, AlertCondition) else condition
    target = fields.get("target_price", alert.target_price)
    rearm = (
        "condition" in fields or "target_price" in fields
        or (fields.get("is_active") is True and (alert.triggered_at is not None or not alert.is_active))
    )
    if rearm:
        quote = _quote_or_404(alert.symbol)
        _validate_target(condition, target, quote)
        alert.condition, alert.target_price = condition, target
        alert.triggered_at = alert.triggered_price = None
        alert.seen = False
        alert.price_at_creation = float(quote["price"])
        alert.is_active = True
    if fields.get("is_active") is False:
        alert.is_active = False
    db.commit()
    db.refresh(alert)
    return alert


def check_alerts(db: Session, user_id: Optional[int] = None) -> List[models.PriceAlert]:
    """Aktif alarmları güncel fiyatlarla karşılaştırır; gerçekleşenleri işaretler."""
    q = db.query(models.PriceAlert).filter(
        models.PriceAlert.is_active.is_(True), models.PriceAlert.triggered_at.is_(None))
    if user_id is not None:
        q = q.filter(models.PriceAlert.user_id == user_id)
    fired = []
    for alert in q.all():
        quote = get_quote(alert.symbol, allow_fetch=False)
        if not quote:
            continue
        price = float(quote["price"])
        if condition_met(alert.condition, price, alert.target_price):
            alert.triggered_at = now_local()
            alert.triggered_price = price
            alert.seen = False
            fired.append(alert)
    if fired:
        db.commit()
        logger.info("%s fiyat alarmı tetiklendi.", len(fired))
    return fired


def check_all_alerts() -> int:
    """Arka plan görevi için: kendi veritabanı oturumunu açar."""
    from backend.app.database import SessionLocal

    try:
        with SessionLocal() as db:
            return len(check_alerts(db))
    except Exception as exc:  # pragma: no cover - görev çökmemeli
        logger.warning("Alarm kontrolü başarısız: %s", exc)
        return 0
