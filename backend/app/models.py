"""
Veritabanı Modelleri (Entity'ler)
=================================
Projede 9 iş tablosu (+ fiyat önbelleği tablosu market_prices) bulunur:

    User ─┬─< Account ─────────┐
          ├─< Category ────────┤
          ├─< Transaction >────┘   (hesap, kategori, hedef, portföy ile ilişkili)
          ├─< Budget >── Category
          ├─< FinancialGoal
          ├─< Portfolio ─< Asset
          └─< PriceAlert

  ─<  : "bire-çok" ilişki
"""
from datetime import datetime

from sqlalchemy import (
    Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import relationship

from backend.app.database import Base


def local_now() -> datetime:
    """
    Zaman damgaları sunucunun yerel saatinde saklanır (işlem tarihleriyle tutarlı olsun diye).
    Canlı ortamda sunucu saat dilimi TZ=Europe/Istanbul olarak ayarlanmalıdır (bkz. Dockerfile).
    """
    return datetime.now().replace(microsecond=0)


# --------------------------------------------------------------------------- 1
class User(Base):
    """Platform kullanıcısı. Rolü USER veya ADMIN olabilir."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(100), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, default="USER")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=local_now)
    updated_at = Column(DateTime, nullable=False, default=local_now, onupdate=local_now)

    accounts = relationship("Account", back_populates="user", cascade="all, delete-orphan")
    categories = relationship("Category", back_populates="user", cascade="all, delete-orphan")
    transactions = relationship("Transaction", back_populates="user", cascade="all, delete-orphan")
    budgets = relationship("Budget", back_populates="user", cascade="all, delete-orphan")
    financial_goals = relationship("FinancialGoal", back_populates="user", cascade="all, delete-orphan")
    portfolios = relationship("Portfolio", back_populates="user", cascade="all, delete-orphan")
    assets = relationship("Asset", back_populates="user", cascade="all, delete-orphan")
    price_alerts = relationship("PriceAlert", back_populates="user", cascade="all, delete-orphan")


# --------------------------------------------------------------------------- 2
class Account(Base):
    """
    Para hesabı / cüzdan (nakit, banka, birikim, kredi kartı).
    Bakiye veritabanında tutulmaz; açılış bakiyesi + işlemlerden HER SEFERİNDE
    hesaplanır. Böylece bakiye ile işlem geçmişi asla tutarsız olamaz.
    """
    __tablename__ = "accounts"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_account_user_name"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    account_type = Column(String(20), nullable=False)
    currency = Column(String(3), nullable=False, default="TRY")
    opening_balance = Column(Float, nullable=False, default=0.0)
    credit_limit = Column(Float, nullable=False, default=0.0)  # yalnızca CREDIT_CARD için anlamlı
    description = Column(String(255), nullable=True)
    is_archived = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, nullable=False, default=local_now)

    user = relationship("User", back_populates="accounts")


# --------------------------------------------------------------------------- 3
class Category(Base):
    """
    Gelir / gider kategorisi.
    user_id NULL ise "sistem kategorisi"dir: tüm kullanıcılar görür,
    yalnızca ADMIN değiştirebilir.
    """
    __tablename__ = "categories"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    name = Column(String(50), nullable=False)
    category_type = Column(String(10), nullable=False)
    color = Column(String(7), nullable=False, default="#6366F1")
    icon = Column(String(30), nullable=True)
    created_at = Column(DateTime, nullable=False, default=local_now)

    user = relationship("User", back_populates="categories")


# --------------------------------------------------------------------------- 4
class Transaction(Base):
    """
    Tüm para hareketlerinin tutulduğu defter.
      INCOME   : account_id + category_id
      EXPENSE  : account_id + category_id
      TRANSFER : hesap→hesap (account_id → target_account_id)
                 hesap→hedef (account_id + goal_id) / hedef→hesap (target_account_id + goal_id)
      BUY/SELL : portfolio_id + symbol + quantity + unit_price (account_id opsiyonel)
    """
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    transaction_type = Column(String(10), nullable=False, index=True)

    account_id = Column(Integer, ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=True, index=True)
    target_account_id = Column(Integer, ForeignKey("accounts.id", ondelete="RESTRICT"), nullable=True)
    category_id = Column(Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=True, index=True)
    goal_id = Column(Integer, ForeignKey("financial_goals.id", ondelete="SET NULL"), nullable=True)
    portfolio_id = Column(Integer, ForeignKey("portfolios.id", ondelete="SET NULL"), nullable=True)

    symbol = Column(String(30), nullable=True)
    quantity = Column(Float, nullable=True)
    unit_price = Column(Float, nullable=True)

    amount = Column(Float, nullable=False)
    currency = Column(String(3), nullable=False, default="TRY")
    transaction_date = Column(DateTime, nullable=False, default=local_now, index=True)
    description = Column(String(255), nullable=True)
    created_at = Column(DateTime, nullable=False, default=local_now)

    user = relationship("User", back_populates="transactions")
    account = relationship("Account", foreign_keys=[account_id])
    target_account = relationship("Account", foreign_keys=[target_account_id])
    category = relationship("Category")
    goal = relationship("FinancialGoal")
    portfolio = relationship("Portfolio")


# --------------------------------------------------------------------------- 5
class Budget(Base):
    """Bir gider kategorisi için aylık harcama limiti."""
    __tablename__ = "budgets"
    __table_args__ = (
        UniqueConstraint("user_id", "category_id", "year", "month", name="uq_budget_period"),
    )

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    category_id = Column(Integer, ForeignKey("categories.id", ondelete="CASCADE"), nullable=False)
    year = Column(Integer, nullable=False)
    month = Column(Integer, nullable=False)
    limit_amount = Column(Float, nullable=False)
    alert_threshold = Column(Integer, nullable=False, default=80)  # yüzde
    created_at = Column(DateTime, nullable=False, default=local_now)

    user = relationship("User", back_populates="budgets")
    category = relationship("Category")


# --------------------------------------------------------------------------- 6
class FinancialGoal(Base):
    """Birikim hedefi (ör. "Yaz tatili için 60.000 TL")."""
    __tablename__ = "financial_goals"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(120), nullable=False)
    target_amount = Column(Float, nullable=False)
    current_amount = Column(Float, nullable=False, default=0.0)
    deadline = Column(Date, nullable=False)
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=local_now)

    user = relationship("User", back_populates="financial_goals")


# --------------------------------------------------------------------------- 7
class Portfolio(Base):
    """Yatırım portföyü (ör. "Kripto Cüzdanım", "BIST Hisseleri")."""
    __tablename__ = "portfolios"
    __table_args__ = (UniqueConstraint("user_id", "name", name="uq_portfolio_user_name"),)

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    description = Column(String(255), nullable=True)
    created_at = Column(DateTime, nullable=False, default=local_now)

    user = relationship("User", back_populates="portfolios")
    assets = relationship("Asset", back_populates="portfolio", cascade="all, delete-orphan")


# --------------------------------------------------------------------------- 8
class Asset(Base):
    """Portföydeki yatırım varlığı. Ortalama maliyet ağırlıklı ortalama ile tutulur."""
    __tablename__ = "assets"
    __table_args__ = (UniqueConstraint("portfolio_id", "symbol", name="uq_asset_portfolio_symbol"),)

    id = Column(Integer, primary_key=True, index=True)
    portfolio_id = Column(Integer, ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String(30), nullable=False, index=True)
    name = Column(String(100), nullable=False)
    asset_type = Column(String(20), nullable=False)
    currency = Column(String(3), nullable=False, default="USD")
    quantity = Column(Float, nullable=False, default=0.0)
    average_buy_price = Column(Float, nullable=False, default=0.0)
    created_at = Column(DateTime, nullable=False, default=local_now)
    updated_at = Column(DateTime, nullable=False, default=local_now, onupdate=local_now)

    portfolio = relationship("Portfolio", back_populates="assets")
    user = relationship("User", back_populates="assets")


# --------------------------------------------------------------------------- 9
class PriceAlert(Base):
    """
    Fiyat alarmı: "Gram altın 3.500 TL'nin altına inince haber ver".
    Arka plan görevi her fiyat yenilemesinden sonra koşulu kontrol eder; gerçekleşince
    triggered_at / triggered_price doldurulur ve kullanıcıya bildirim gösterilir.
    """
    __tablename__ = "price_alerts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    symbol = Column(String(30), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    currency = Column(String(3), nullable=False)
    condition = Column(String(10), nullable=False)          # ABOVE | BELOW
    target_price = Column(Float, nullable=False)
    price_at_creation = Column(Float, nullable=False)
    note = Column(String(200), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True)
    triggered_at = Column(DateTime, nullable=True)
    triggered_price = Column(Float, nullable=True)
    seen = Column(Boolean, nullable=False, default=False)   # bildirim kullanıcıya gösterildi mi
    created_at = Column(DateTime, nullable=False, default=local_now)

    user = relationship("User", back_populates="price_alerts")


# --------------------------------------------------------------------------- 10
class MarketPrice(Base):
    """
    Piyasa fiyatlarının son bilinen değerleri (Binance / Yahoo Finance).
    Arka plan görevi fiyatları düzenli aralıklarla günceller ve buraya yazar;
    sunucu yeniden başlasa bile son gerçek fiyatlar kaybolmaz.
    """
    __tablename__ = "market_prices"

    symbol = Column(String(30), primary_key=True)
    name = Column(String(120), nullable=False)
    asset_type = Column(String(20), nullable=False)
    currency = Column(String(3), nullable=False)
    price = Column(Float, nullable=False)
    change_24h = Column(Float, nullable=False, default=0.0)
    change_amount = Column(Float, nullable=False, default=0.0)
    high_24h = Column(Float, nullable=True)
    low_24h = Column(Float, nullable=True)
    source = Column(String(30), nullable=False)
    fetched_at = Column(DateTime, nullable=False, default=local_now)
