"""
Sabit Değer Kümeleri (Enum)
===========================
Swagger arayüzünde bu alanlar açılır liste (dropdown) olarak görünür ve
API yalnızca burada tanımlı değerleri kabul eder.
"""
from enum import Enum


class UserRole(str, Enum):
    USER = "USER"     # Standart kullanıcı: yalnızca kendi verilerini yönetir
    ADMIN = "ADMIN"   # Yönetici: kullanıcıları ve sistem kategorilerini yönetir


class AccountType(str, Enum):
    CASH = "CASH"                # Nakit cüzdan
    BANK = "BANK"                # Vadesiz banka hesabı
    SAVINGS = "SAVINGS"          # Birikim / vadeli hesap
    CREDIT_CARD = "CREDIT_CARD"  # Kredi kartı (limit kadar eksi bakiyeye izin verilir)


class Currency(str, Enum):
    TRY = "TRY"
    USD = "USD"
    EUR = "EUR"
    GBP = "GBP"


class CategoryType(str, Enum):
    INCOME = "INCOME"    # Gelir kategorisi (Maaş, Freelance...)
    EXPENSE = "EXPENSE"  # Gider kategorisi (Kira, Market...)


class TransactionType(str, Enum):
    INCOME = "INCOME"      # Gelir: hesaba para girer
    EXPENSE = "EXPENSE"    # Gider: hesaptan para çıkar
    TRANSFER = "TRANSFER"  # Kendi hesaplarınız / hedefleriniz arasında para aktarımı
    BUY = "BUY"            # Yatırım varlığı alımı (otomatik oluşur)
    SELL = "SELL"          # Yatırım varlığı satışı (otomatik oluşur)


class CashTransactionType(str, Enum):
    """Kullanıcının /api/transactions üzerinden elle girebileceği işlem türleri."""
    INCOME = "INCOME"
    EXPENSE = "EXPENSE"


class AssetType(str, Enum):
    CRYPTO = "CRYPTO"
    STOCK = "STOCK"
    FOREX = "FOREX"
    COMMODITY = "COMMODITY"
    FUND = "FUND"          # TEFAS yatırım fonu (ör. para piyasası fonu)


class BudgetStatus(str, Enum):
    NORMAL = "NORMAL"      # Uyarı eşiğinin altında
    WARNING = "WARNING"    # Uyarı eşiği aşıldı (ör. %80)
    EXCEEDED = "EXCEEDED"  # Limit aşıldı


class GoalStatus(str, Enum):
    ACTIVE = "ACTIVE"
    COMPLETED = "COMPLETED"
    OVERDUE = "OVERDUE"


class AlertCondition(str, Enum):
    ABOVE = "ABOVE"  # Fiyat hedefin üstüne çıkınca haber ver
    BELOW = "BELOW"  # Fiyat hedefin altına inince haber ver


class AlertStatus(str, Enum):
    ACTIVE = "ACTIVE"        # Fiyat izleniyor
    TRIGGERED = "TRIGGERED"  # Koşul gerçekleşti
    PAUSED = "PAUSED"        # Kullanıcı durdurdu


class TransactionSort(str, Enum):
    DATE_DESC = "date_desc"
    DATE_ASC = "date_asc"
    AMOUNT_DESC = "amount_desc"
    AMOUNT_ASC = "amount_asc"
