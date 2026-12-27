"""
Pydantic Şemaları (İstek / Yanıt Modelleri)
==========================================
- *Create  : POST ile yeni kayıt oluştururken gönderilen gövde
- *Replace : PUT ile kaydın TAMAMINI değiştirirken gönderilen gövde (tüm alanlar zorunlu)
- *Update  : PATCH ile KISMİ güncelleme gövdesi (yalnızca gönderilen alanlar değişir)
- *Response: API'nin döndürdüğü yanıt

Alan kısıtları (min/max uzunluk, > 0 vb.) burada tanımlanır; ihlal edilirse
API otomatik olarak 422 Validation Error döndürür.
"""
from datetime import date, datetime
from typing import Annotated, List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, StringConstraints, model_validator

from backend.app.enums import (
    AccountType, AlertCondition, AlertStatus, AssetType, BudgetStatus, CashTransactionType, CategoryType, Currency, GoalStatus,
    TransactionType, UserRole,
)

# ----------------------------------------------------------- Ortak tipler
Name100 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Name50 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50)]
Text255 = Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)]
Password = Annotated[str, StringConstraints(min_length=6, max_length=72)]
HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")]
PositiveMoney = Annotated[float, Field(gt=0, le=1_000_000_000_000)]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class MessageResponse(BaseModel):
    detail: str


# ----------------------------------------------------------- Hata yanıtları
class ValidationErrorItem(BaseModel):
    field: str = Field(..., examples=["amount"])
    message: str = Field(..., examples=["0 değerinden büyük olmalıdır."])


class ErrorResponse(BaseModel):
    success: bool = False
    status_code: int = Field(..., examples=[404])
    error: str = Field(..., examples=["NOT_FOUND"])
    detail: str = Field(..., examples=["Hesap bulunamadı."])
    path: str = Field(..., examples=["/api/accounts/99"])
    timestamp: str = Field(..., examples=["2026-10-18T09:30:00Z"])


class ValidationErrorResponse(ErrorResponse):
    errors: List[ValidationErrorItem] = []


# ============================================================ AUTH & USER
class UserRegister(BaseModel):
    full_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]
    email: EmailStr
    password: Password

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "full_name": "Ayşe Demir", "email": "ayse@example.com", "password": "guvenli123",
    }]})


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=1)

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "email": "demo@pocketpulse.com", "password": "password123",
    }]})


class UserResponse(ORMModel):
    id: int
    full_name: str
    email: str
    role: UserRole
    is_active: bool
    created_at: datetime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(..., description="Token geçerlilik süresi (saniye)")
    user: UserResponse


class OAuthTokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserProfileUpdate(BaseModel):
    full_name: Optional[Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=100)]] = None
    email: Optional[EmailStr] = None

    model_config = ConfigDict(json_schema_extra={"examples": [{"full_name": "Ayşe Demir Yılmaz"}]})


class PasswordChange(BaseModel):
    current_password: str = Field(..., min_length=1)
    new_password: Password

    @model_validator(mode="after")
    def _different(self):
        if self.current_password == self.new_password:
            raise ValueError("Yeni şifre mevcut şifreyle aynı olamaz.")
        return self

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "current_password": "guvenli123", "new_password": "dahaGuvenli456",
    }]})


# ================================================================== ADMIN
class AdminUserResponse(UserResponse):
    account_count: int = 0
    transaction_count: int = 0
    portfolio_count: int = 0


class AdminUserUpdate(BaseModel):
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None

    model_config = ConfigDict(json_schema_extra={"examples": [{"is_active": False}]})


class SystemStats(BaseModel):
    total_users: int
    active_users: int
    admin_users: int
    total_accounts: int
    total_transactions: int
    total_budgets: int
    total_goals: int
    total_portfolios: int
    total_assets: int
    system_category_count: int


# =============================================================== ACCOUNTS
class AccountBase(BaseModel):
    name: Name100
    account_type: AccountType
    currency: Currency = Currency.TRY
    opening_balance: float = Field(0.0, description="Hesabın uygulamaya eklendiği andaki bakiyesi")
    credit_limit: float = Field(0.0, ge=0, description="Yalnızca CREDIT_CARD için: kullanılabilir limit")
    description: Optional[Text255] = None

    @model_validator(mode="after")
    def _credit_rules(self):
        if self.account_type != AccountType.CREDIT_CARD and self.credit_limit > 0:
            raise ValueError("Kredi limiti yalnızca CREDIT_CARD türündeki hesaplar için tanımlanabilir.")
        if self.account_type != AccountType.CREDIT_CARD and self.opening_balance < 0:
            raise ValueError("Kredi kartı dışındaki hesapların açılış bakiyesi negatif olamaz.")
        return self


class AccountCreate(AccountBase):
    model_config = ConfigDict(json_schema_extra={"examples": [{
        "name": "Ziraat Vadesiz", "account_type": "BANK", "currency": "TRY",
        "opening_balance": 15000, "credit_limit": 0, "description": "Maaş yatan hesap",
    }]})


class AccountReplace(AccountBase):
    is_archived: bool = False


class AccountUpdate(BaseModel):
    name: Optional[Name100] = None
    account_type: Optional[AccountType] = None
    currency: Optional[Currency] = None
    opening_balance: Optional[float] = None
    credit_limit: Optional[float] = Field(None, ge=0)
    description: Optional[Text255] = None
    is_archived: Optional[bool] = None

    model_config = ConfigDict(json_schema_extra={"examples": [{"name": "Ziraat Maaş Hesabı"}]})


class AccountResponse(ORMModel):
    id: int
    name: str
    account_type: AccountType
    currency: Currency
    opening_balance: float
    credit_limit: float
    description: Optional[str] = None
    is_archived: bool
    created_at: datetime
    balance: float = Field(..., description="Açılış bakiyesi + tüm işlemler (hesap para biriminde)")
    available_balance: float = Field(..., description="Harcanabilir tutar (kredi kartında bakiye + limit)")
    balance_in_base: float = Field(..., description="Bakiyenin TRY karşılığı (güncel kur)")
    transaction_count: int


class TransferCreate(BaseModel):
    from_account_id: int
    to_account_id: int
    amount: PositiveMoney
    transaction_date: Optional[datetime] = None
    description: Optional[Text255] = None

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "from_account_id": 1, "to_account_id": 2, "amount": 2500, "description": "ATM'den nakit çekim",
    }]})


# ============================================================= CATEGORIES
class CategoryCreate(BaseModel):
    name: Name50
    category_type: CategoryType
    color: HexColor = "#6366F1"
    icon: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=30)]] = None

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "name": "Kahve", "category_type": "EXPENSE", "color": "#A16207", "icon": "coffee",
    }]})


class CategoryUpdate(BaseModel):
    name: Optional[Name50] = None
    category_type: Optional[CategoryType] = None
    color: Optional[HexColor] = None
    icon: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=30)]] = None


class CategoryResponse(ORMModel):
    id: int
    name: str
    category_type: CategoryType
    color: str
    icon: Optional[str] = None
    is_system: bool = Field(..., description="true ise tüm kullanıcılara açık, yalnızca ADMIN düzenleyebilir")
    created_at: datetime


# =========================================================== TRANSACTIONS
class TransactionCreate(BaseModel):
    transaction_type: CashTransactionType
    account_id: int
    category_id: int
    amount: PositiveMoney
    transaction_date: Optional[datetime] = Field(None, description="Boş bırakılırsa şu an kullanılır. Gelecek tarih olamaz.")
    description: Optional[Text255] = None

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "transaction_type": "EXPENSE", "account_id": 1, "category_id": 7,
        "amount": 750.50, "description": "Haftalık market alışverişi",
    }]})


class TransactionReplace(BaseModel):
    transaction_type: CashTransactionType
    account_id: int
    category_id: int
    amount: PositiveMoney
    transaction_date: datetime
    description: Optional[Text255] = None


class TransactionUpdate(BaseModel):
    transaction_type: Optional[CashTransactionType] = None
    account_id: Optional[int] = None
    category_id: Optional[int] = None
    amount: Optional[PositiveMoney] = None
    transaction_date: Optional[datetime] = None
    description: Optional[Text255] = None

    model_config = ConfigDict(json_schema_extra={"examples": [{"amount": 820.0}]})


class TransactionResponse(BaseModel):
    id: int
    transaction_type: TransactionType
    amount: float
    currency: str
    transaction_date: datetime
    description: Optional[str] = None
    account_id: Optional[int] = None
    account_name: Optional[str] = None
    target_account_id: Optional[int] = None
    target_account_name: Optional[str] = None
    category_id: Optional[int] = None
    category_name: Optional[str] = None
    goal_id: Optional[int] = None
    goal_title: Optional[str] = None
    portfolio_id: Optional[int] = None
    symbol: Optional[str] = None
    quantity: Optional[float] = None
    unit_price: Optional[float] = None
    created_at: datetime
    warnings: List[str] = Field(default_factory=list, description="Bütçe uyarıları gibi iş kuralı bildirimleri")


class TransactionListResponse(BaseModel):
    total: int = Field(..., description="Filtreye uyan toplam kayıt sayısı")
    limit: int
    offset: int
    items: List[TransactionResponse]


class CashflowSummary(BaseModel):
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    base_currency: str
    total_income: float
    total_expense: float
    net_cash_flow: float
    total_investment_buy: float
    total_investment_sell: float
    transaction_count: int


# ================================================================ BUDGETS
class BudgetCreate(BaseModel):
    category_id: int
    year: int = Field(..., ge=2000, le=2100)
    month: int = Field(..., ge=1, le=12)
    limit_amount: PositiveMoney
    alert_threshold: int = Field(80, ge=1, le=100, description="Harcama limitin yüzde kaçına ulaşınca uyarı verilsin")

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "category_id": 8, "year": 2026, "month": 10, "limit_amount": 12000, "alert_threshold": 80,
    }]})


class BudgetReplace(BudgetCreate):
    pass


class BudgetUpdate(BaseModel):
    category_id: Optional[int] = None
    year: Optional[int] = Field(None, ge=2000, le=2100)
    month: Optional[int] = Field(None, ge=1, le=12)
    limit_amount: Optional[PositiveMoney] = None
    alert_threshold: Optional[int] = Field(None, ge=1, le=100)

    model_config = ConfigDict(json_schema_extra={"examples": [{"limit_amount": 15000}]})


class BudgetResponse(BaseModel):
    id: int
    category_id: int
    category_name: str
    year: int
    month: int
    period_label: str = Field(..., examples=["Ekim 2026"])
    limit_amount: float
    alert_threshold: int
    spent_amount: float
    remaining_amount: float
    usage_percentage: float
    status: BudgetStatus
    status_message: str
    projected_spent: float = Field(..., description="Bu hızla ay sonunda harcanmış olacak tahmini tutar")
    projected_usage_percentage: float
    projected_status: BudgetStatus = Field(..., description="Ay sonu tahmini duruma göre")
    exhaust_date: Optional[date] = Field(None, description="Bu hızla bütçenin biteceği tahmini gün (ay içindeyse)")
    forecast_message: str
    currency: str = "TRY"
    created_at: datetime


class BudgetOverview(BaseModel):
    year: int
    month: int
    period_label: str
    total_limit: float
    total_spent: float
    total_remaining: float
    usage_percentage: float
    exceeded_count: int
    warning_count: int
    budgets: List[BudgetResponse]


# ================================================================== GOALS
class GoalCreate(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    target_amount: PositiveMoney
    current_amount: float = Field(0.0, ge=0, description="Hedefe daha önce ayrılmış tutar")
    deadline: date = Field(..., description="Hedef tarihi (bugünden sonra olmalı)")
    notes: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]] = None

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "title": "Yeni Laptop", "target_amount": 45000, "current_amount": 5000,
        "deadline": "2027-03-01", "notes": "Yazılım geliştirme için",
    }]})


class GoalReplace(GoalCreate):
    pass


class GoalUpdate(BaseModel):
    title: Optional[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]] = None
    target_amount: Optional[PositiveMoney] = None
    deadline: Optional[date] = None
    notes: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=1000)]] = None

    model_config = ConfigDict(json_schema_extra={"examples": [{"target_amount": 50000}]})


class GoalMoneyMove(BaseModel):
    amount: PositiveMoney
    account_id: Optional[int] = Field(
        None, description="Verilirse para bu TRY hesabından çekilir / bu hesaba aktarılır ve hesap bakiyesi değişir."
    )
    description: Optional[Text255] = None

    model_config = ConfigDict(json_schema_extra={"examples": [{"amount": 2000, "account_id": 1}]})


class GoalResponse(BaseModel):
    id: int
    title: str
    target_amount: float
    current_amount: float
    remaining_amount: float
    deadline: date
    notes: Optional[str] = None
    created_at: datetime
    progress_percentage: float
    days_left: int
    status: GoalStatus
    monthly_required_saving: float = Field(..., description="Hedefe zamanında ulaşmak için ayda biriktirilmesi gereken tutar")
    monthly_pace: float = Field(..., description="Şimdiye kadarki ortalama aylık birikim hızı")
    projected_completion_date: Optional[date] = Field(None, description="Bu hızla hedefe ulaşılacak tahmini tarih")
    on_track: Optional[bool] = Field(None, description="Tahmini tarih son tarihten önce mi?")
    currency: str = "TRY"


class GoalMoneyMoveResponse(BaseModel):
    detail: str
    goal: GoalResponse
    transaction: Optional[TransactionResponse] = None


# ============================================================= PORTFOLIOS
class PortfolioCreate(BaseModel):
    name: Name100
    description: Optional[Text255] = None

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "name": "Uzun Vadeli Hisseler", "description": "Temettü odaklı BIST hisseleri",
    }]})


class PortfolioReplace(PortfolioCreate):
    pass


class PortfolioUpdate(BaseModel):
    name: Optional[Name100] = None
    description: Optional[Text255] = None


class AssetResponse(BaseModel):
    id: int
    portfolio_id: int
    symbol: str
    name: str
    asset_type: AssetType
    currency: str
    quantity: float
    average_buy_price: float
    current_price: float
    price_source: str = Field(..., description="BINANCE, YAHOO_FINANCE, OFFLINE_REFERENCE veya COST (fiyat alınamadı)")
    change_24h: float
    current_value: float = Field(..., description="Miktar × güncel fiyat (varlığın para biriminde)")
    total_cost: float = Field(..., description="Miktar × ortalama alış fiyatı")
    pnl_amount: float
    pnl_percentage: float
    current_value_in_base: float = Field(..., description="Güncel değerin TRY karşılığı")
    pnl_in_base: float
    updated_at: datetime


class PortfolioResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    created_at: datetime
    asset_count: int
    total_value: float
    total_cost: float
    total_pnl: float
    total_pnl_percent: float
    currency: str = Field("TRY", description="Portföy toplamları TRY cinsindendir")


class PortfolioDetailResponse(PortfolioResponse):
    assets: List[AssetResponse] = []


# ================================================================= ASSETS
def _quantity_or_amount(model):
    """Adet ya da TL tutarından yalnızca biri verilmelidir."""
    if (model.quantity is None) == (model.amount_try is None):
        raise ValueError("Adet (quantity) ya da TL tutarı (amount_try) alanlarından yalnızca birini girin.")
    return model


class AssetBuy(BaseModel):
    portfolio_id: int
    symbol: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
    quantity: Optional[Annotated[float, Field(gt=0)]] = Field(None, description="Alınacak adet (ya da amount_try)")
    amount_try: Optional[Annotated[float, Field(gt=0, le=1_000_000_000)]] = Field(
        None, description="Adet yerine toplam TL tutarı: adet sistem tarafından hesaplanır "
                          "(hisse ve fonlarda tam adet, altın/döviz/kriptoda küsuratlı)")
    unit_price: Optional[Annotated[float, Field(gt=0)]] = Field(
        None, description="Boş bırakılırsa güncel piyasa fiyatı kullanılır"
    )
    name: Optional[Name100] = Field(None, description="Boş bırakılırsa piyasa verisinden alınır")
    account_id: Optional[int] = Field(
        None, description="Verilirse ödeme bu hesaptan düşülür (hesap ile varlık para birimi aynı olmalı)"
    )

    model_config = ConfigDict(json_schema_extra={"examples": [
        {"portfolio_id": 2, "symbol": "THYAO.IS", "quantity": 10, "unit_price": 310.5},
        {"portfolio_id": 2, "symbol": "ZBJ", "amount_try": 10000},
    ]})

    check_quantity_or_amount = model_validator(mode="after")(_quantity_or_amount)


class AssetUpdate(BaseModel):
    name: Optional[Name100] = None
    asset_type: Optional[AssetType] = None


class AssetSell(BaseModel):
    quantity: Optional[Annotated[float, Field(gt=0)]] = Field(None, description="Satılacak adet (ya da amount_try)")
    amount_try: Optional[Annotated[float, Field(gt=0, le=1_000_000_000)]] = Field(
        None, description="Adet yerine satılacak toplam TL tutarı")
    unit_price: Optional[Annotated[float, Field(gt=0)]] = Field(
        None, description="Boş bırakılırsa güncel piyasa fiyatı kullanılır"
    )
    account_id: Optional[int] = Field(None, description="Verilirse satış tutarı bu hesaba eklenir")
    description: Optional[Text255] = None

    model_config = ConfigDict(json_schema_extra={"examples": [{"quantity": 5, "unit_price": 330}, {"amount_try": 2500}]})

    check_quantity_or_amount = model_validator(mode="after")(_quantity_or_amount)


class AssetTradeResponse(BaseModel):
    detail: str
    transaction: TransactionResponse
    asset: Optional[AssetResponse] = Field(None, description="Varlığın işlem sonrası durumu (tamamı satıldıysa null)")
    realized_pnl: Optional[float] = Field(None, description="Satışta gerçekleşen kâr/zarar (varlığın para biriminde)")
    remaining_quantity: float
    asset_closed: bool = False


# ================================================================= MARKET
class MarketQuote(BaseModel):
    symbol: str
    name: str
    asset_type: str
    price: float
    change_24h: float
    change_amount: float = 0.0
    high_24h: float
    low_24h: float
    currency: str
    source: str
    is_live: bool
    updated_at: str
    price_date: Optional[str] = Field(None, description="Fonlarda TEFAS'ın açıkladığı fiyatın günü (YYYY-MM-DD)")


class HistoryPoint(BaseModel):
    t: int = Field(..., description="Zaman (epoch milisaniye)")
    p: float = Field(..., description="Fiyat")


class MarketHistory(BaseModel):
    symbol: str
    name: str
    asset_type: str
    currency: str
    range: str = Field(..., description="1d | 1w | 1m | 1y")
    points: List[HistoryPoint]
    first: float
    last: float
    high: float
    low: float
    change_amount: float
    change_percent: float


class WhatIfResult(BaseModel):
    symbol: str
    name: str
    asset_type: str
    currency: str
    range: str = Field(..., description="Hesapta kullanılan fiyat serisi: 1w | 1m | 1y | 2y")
    requested_date: Optional[date] = Field(None, description="Seçilen alış tarihi (verildiyse)")
    amount: float = Field(..., description="Yatırılan tutar (TRY)")
    start_time: int = Field(..., description="Başlangıç anı (epoch ms)")
    start_price: float
    end_price: float
    units: float = Field(..., description="O gün alınabilecek miktar")
    value: float = Field(..., description="Bugünkü değeri (TRY)")
    pnl: float
    pnl_percent: float


class MarketStatus(BaseModel):
    mode: str
    stored_symbols: int
    live_symbols: int
    last_crypto_refresh: Optional[str] = None
    last_other_refresh: Optional[str] = None
    sources: dict


class CurrencyConversion(BaseModel):
    amount: float
    from_currency: Currency
    to_currency: Currency
    rate: float
    result: float


# ============================================================== DASHBOARD
class AssetDistributionItem(BaseModel):
    name: str
    symbol: str
    asset_type: str
    current_value: float
    percentage: float
    color: str


class DashboardSummary(BaseModel):
    base_currency: str
    total_net_worth: float = Field(..., description="Hesap bakiyeleri + yatırımlar + hedef birikimleri (TRY)")
    cash_balance_total: float
    total_investments_value: float
    total_investments_cost: float
    total_investments_pnl: float
    total_investments_pnl_percent: float
    goals_saved_total: float
    this_month_income: float
    this_month_expense: float
    this_month_net: float
    savings_rate: float = Field(..., description="Bu ay gelirin yüzde kaçı biriktirildi")
    account_count: int
    portfolio_count: int
    asset_count: int
    accounts: List[AccountResponse]
    asset_distribution: List[AssetDistributionItem]
    budget_alerts: List[BudgetResponse]
    recent_transactions: List[TransactionResponse]
    goals: List[GoalResponse]


# ================================================================ REPORTS
class CategoryBreakdownItem(BaseModel):
    category_id: Optional[int] = None
    category_name: str
    color: str
    total: float
    percentage: float
    transaction_count: int


class MonthlyReport(BaseModel):
    year: int
    month: int
    period_label: str
    base_currency: str
    total_income: float
    total_expense: float
    net: float
    savings_rate: float
    daily_average_expense: float
    previous_month_expense: float
    expense_change_percent: Optional[float] = Field(None, description="Önceki aya göre gider değişimi (%)")
    income_by_category: List[CategoryBreakdownItem]
    expense_by_category: List[CategoryBreakdownItem]
    top_expenses: List[TransactionResponse]


class TrendPoint(BaseModel):
    year: int
    month: int
    label: str
    income: float
    expense: float
    net: float


class TrendReport(BaseModel):
    base_currency: str
    months: int
    average_income: float
    average_expense: float
    points: List[TrendPoint]


class CategoryBreakdownReport(BaseModel):
    start_date: date
    end_date: date
    transaction_type: CashTransactionType
    base_currency: str
    total: float
    items: List[CategoryBreakdownItem]


# ================================================================= INSIGHTS
class Insight(BaseModel):
    kind: str = Field(..., examples=["category_change"])
    tone: str = Field(..., description="positive | negative | neutral")
    title: str
    text: str
    link: Optional[str] = Field(None, description="Ayrıntı için arayüzdeki sayfa")


# =================================================================== ALERTS
class AlertCreate(BaseModel):
    symbol: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]
    condition: AlertCondition = Field(..., description="ABOVE: fiyat hedefin üstüne çıkınca, BELOW: altına inince")
    target_price: PositiveMoney
    note: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]] = None

    model_config = ConfigDict(json_schema_extra={"examples": [{
        "symbol": "GRAMALTIN", "condition": "BELOW", "target_price": 3500, "note": "Altın alma zamanı",
    }]})


class AlertUpdate(BaseModel):
    condition: Optional[AlertCondition] = None
    target_price: Optional[PositiveMoney] = None
    note: Optional[Annotated[str, StringConstraints(strip_whitespace=True, max_length=200)]] = None
    is_active: Optional[bool] = Field(None, description="false: alarmı durdur, true: yeniden başlat")

    model_config = ConfigDict(json_schema_extra={"examples": [{"target_price": 3450}]})


class AlertResponse(BaseModel):
    id: int
    symbol: str
    name: str
    currency: str
    condition: AlertCondition
    target_price: float
    price_at_creation: float
    current_price: Optional[float] = None
    distance_percent: Optional[float] = Field(None, description="Hedefe kalan uzaklık (%); pozitifse fiyat hedefe yaklaşmalı")
    status: AlertStatus
    note: Optional[str] = None
    triggered_at: Optional[datetime] = None
    triggered_price: Optional[float] = None
    seen: bool
    created_at: datetime
    message: str


class HealthResponse(BaseModel):
    status: str
    database: str
    market_mode: str
    version: str
    environment: str
    server_time: str
