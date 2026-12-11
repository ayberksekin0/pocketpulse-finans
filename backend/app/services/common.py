"""Servisler arasında paylaşılan küçük yardımcı fonksiyonlar."""
from datetime import date, datetime, timedelta
from typing import Optional, Tuple, Type, TypeVar

from sqlalchemy.orm import Session

from backend.app import models
from backend.app.exceptions import BusinessRuleError, NotFoundError

TR_MONTHS = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
             "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]

M = TypeVar("M")


def money(value: float) -> float:
    """Para tutarlarını 2 ondalık basamağa yuvarlar."""
    return round(float(value or 0.0) + 0.0, 2)


def fmt(value: float) -> str:
    """Tutarı Türkçe biçimde yazar: 12345.5 → '12.345,50'"""
    return f"{value:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


_ONES = {0: "ı", 1: "i", 2: "si", 3: "ü", 4: "ü", 5: "i", 6: "sı", 7: "si", 8: "i", 9: "u"}
_TENS = {1: "u", 2: "si", 3: "u", 4: "ı", 5: "si", 6: "ı", 7: "i", 8: "i", 9: "ı"}


def pct(value: float, case: str = "poss") -> str:
    """
    Yüzdeyi Türkçe ekiyle yazar (ek, sayının okunuşuna göre değişir):
        pct(32) → "%32'si"   (otuz iki-si)      pct(53, "acc") → "%53'ünü"
        pct(40) → "%40'ı"    (kırk-ı)           pct(100)       → "%100'ü"
    case: "poss" (…'si: "gelirin %32'si") veya "acc" (…'sini: "%32'sini harcadınız")
    """
    n = int(round(abs(value)))
    if n % 10:
        suffix = _ONES[n % 10]
    elif n % 100:
        suffix = _TENS[(n % 100) // 10]
    elif n == 0:
        suffix = "ı"
    elif n % 1000:
        suffix = "ü"   # yüz
    else:
        suffix = "i"   # bin
    if case == "acc":
        suffix = suffix + "n" + suffix[-1]
    sign = "-" if value < 0 and n else ""
    return f"%{sign}{n}'{suffix}"


def period_label(year: int, month: int) -> str:
    return f"{TR_MONTHS[month - 1]} {year}"


def month_range(year: int, month: int) -> Tuple[datetime, datetime]:
    """[ayın ilk günü 00:00, sonraki ayın ilk günü 00:00) aralığını döndürür."""
    start = datetime(year, month, 1)
    end = datetime(year + 1, 1, 1) if month == 12 else datetime(year, month + 1, 1)
    return start, end


def shift_month(year: int, month: int, delta: int) -> Tuple[int, int]:
    idx = year * 12 + (month - 1) + delta
    return idx // 12, idx % 12 + 1


def get_owned_or_404(db: Session, model: Type[M], obj_id: int, user: models.User, resource: str) -> M:
    """
    Kaydı yalnızca isteği yapan kullanıcıya aitse döndürür.
    Başka kullanıcının kaydı için de 404 verilir; böylece başka kullanıcıların
    kayıt ID'lerinin varlığı bile dışarı sızdırılmaz.
    """
    obj = db.query(model).filter(model.id == obj_id, model.user_id == user.id).first()
    if obj is None:
        raise NotFoundError(resource)
    return obj


def today() -> date:
    return date.today()


def now_local() -> datetime:
    """İşlem tarihleri kullanıcının yerel saatine göre tutulur."""
    return datetime.now().replace(microsecond=0)


def normalize_tx_date(value: Optional[datetime]) -> datetime:
    """
    İşlem tarihini doğrular:
      • boşsa şimdiki zaman kullanılır,
      • saat dilimi bilgisi varsa yerel saate çevrilir,
      • gelecekteki bir tarih olamaz (iş kuralı → 400).
    """
    if value is None:
        return now_local()
    if value.tzinfo is not None:
        value = value.astimezone().replace(tzinfo=None)
    if value > now_local() + timedelta(minutes=5):
        raise BusinessRuleError("İşlem tarihi gelecekte olamaz.")
    return value
