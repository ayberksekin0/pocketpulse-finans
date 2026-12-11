"""
Başlangıç / Demo Verileri
=========================
Uygulama ilk açıldığında:
  1) Sistem kategorileri (Maaş, Kira, Market ...) oluşturulur.
  2) Yönetici hesabı   : admin@pocketpulse.com / admin123
  3) Demo kullanıcı    : demo@pocketpulse.com  / password123  (son 3 aya ait gerçekçi verilerle)

Tarihler, verinin yüklendiği güne göre hesaplanır. Sunumdan önce verileri
güncel tarihlerle yeniden oluşturmak için (proje kök klasöründe):

    backend/venv/bin/python -m backend.app.seed --reset
"""
import sys
from datetime import date, datetime, timedelta
from math import ceil
from typing import Dict

from sqlalchemy.orm import Session

from backend.app import models
from backend.app.config import (
    ADMIN_USER_EMAIL, ADMIN_USER_PASSWORD, DEMO_USER_EMAIL, DEMO_USER_PASSWORD,
)
from backend.app.security import hash_password
from backend.app.services.common import now_local, shift_month
from backend.app.services.market import REFERENCE_PRICES

SYSTEM_CATEGORIES = [
    # (ad, tür, renk, ikon)
    ("Maaş", "INCOME", "#2E7D5B", "briefcase"),
    ("Freelance", "INCOME", "#3F8590", "laptop"),
    ("Yatırım Getirisi", "INCOME", "#5F5AA2", "trending-up"),
    ("Kira Geliri", "INCOME", "#6FA7B0", "building"),
    ("Diğer Gelir", "INCOME", "#7A9A3A", "plus-circle"),
    ("Kira", "EXPENSE", "#B5523B", "home"),
    ("Market", "EXPENSE", "#E5992B", "shopping-cart"),
    ("Faturalar", "EXPENSE", "#0F5562", "zap"),
    ("Ulaşım", "EXPENSE", "#6FA7B0", "car"),
    ("Yeme-İçme", "EXPENSE", "#9C4E7B", "utensils"),
    ("Eğlence", "EXPENSE", "#5F5AA2", "film"),
    ("Sağlık", "EXPENSE", "#2E7D5B", "heart"),
    ("Eğitim", "EXPENSE", "#3F8590", "book-open"),
    ("Giyim", "EXPENSE", "#C67E18", "shirt"),
    ("Abonelikler", "EXPENSE", "#7A9A3A", "repeat"),
    ("Diğer Gider", "EXPENSE", "#95A19C", "more-horizontal"),
]

# (tür, kategori / hedef hesap, kaynak hesap, tutar, önceki aylarda gün, bu ayda ayın ne kadarı, açıklama, hangi aylar)
MONTHLY_TEMPLATE = [
    ("INCOME", "Maaş", "bank", 62000, 1, 0.0, "Aylık maaş ödemesi", (0, 1, 2)),
    ("INCOME", "Freelance", "bank", 12500, 20, None, "Web sitesi projesi geliri", (1, 2)),
    ("INCOME", "Diğer Gelir", "usd", 300, 24, None, "Yurtdışı danışmanlık (USD)", (1,)),
    ("EXPENSE", "Kira", "bank", 22000, 3, 0.10, "Konut kirası", (0, 1, 2)),
    ("EXPENSE", "Abonelikler", "cc", 650, 2, 0.05, "Netflix, Spotify, iCloud", (0, 1, 2)),
    ("EXPENSE", "Market", "cc", 2900, 5, 0.20, "Haftalık market alışverişi", (0, 1, 2)),
    ("EXPENSE", "Yeme-İçme", "cc", 1450, 8, 0.30, "Arkadaşlarla akşam yemeği", (0, 1, 2)),
    ("EXPENSE", "Faturalar", "bank", 3850, 10, 0.40, "Elektrik, doğalgaz ve internet", (0, 1, 2)),
    ("TRANSFER", "cash", "bank", 3000, 11, 0.45, "ATM'den nakit çekim", (0, 1, 2)),
    ("EXPENSE", "Ulaşım", "cash", 1900, 12, 0.50, "Akaryakıt ve toplu taşıma", (0, 1, 2)),
    ("EXPENSE", "Market", "cc", 3400, 14, 0.55, "Aylık toplu market alışverişi", (0, 1, 2)),
    ("TRANSFER", "cc", "bank", 12000, 15, 0.60, "Kredi kartı borç ödemesi", (0, 1, 2)),
    ("EXPENSE", "Yeme-İçme", "cash", 1250, 17, 0.65, "Kafe ve öğle yemekleri", (0, 1, 2)),
    ("EXPENSE", "Sağlık", "bank", 900, 18, None, "Diş kontrolü", (2,)),
    ("EXPENSE", "Eğlence", "cc", 1200, 21, 0.75, "Konser bileti", (0, 1, 2)),
    ("EXPENSE", "Giyim", "cc", 2400, 22, None, "Sonbahar kıyafetleri", (1,)),
    ("EXPENSE", "Market", "cc", 2700, 25, 0.85, "Market alışverişi", (0, 1, 2)),
    ("EXPENSE", "Yeme-İçme", "cc", 800, 27, 0.90, "Hafta sonu brunch", (0, 1, 2)),
]
MONTH_FACTOR = {0: 1.0, 1: 0.93, 2: 1.06}  # aylar arasında küçük farklar (trend grafiği için)


def _tx_datetime(offset: int, day: int, frac) -> datetime:
    now = now_local()
    y, m = shift_month(now.year, now.month, -offset)
    if offset == 0:
        day = max(1, ceil(now.day * frac))
    result = datetime(y, m, min(day, 28), 10, 0)
    return min(result, now - timedelta(minutes=1))


def ensure_system_categories(db: Session) -> Dict[str, models.Category]:
    existing = {c.name: c for c in db.query(models.Category).filter(models.Category.user_id.is_(None)).all()}
    for name, ctype, color, icon in SYSTEM_CATEGORIES:
        if name not in existing:
            c = models.Category(user_id=None, name=name, category_type=ctype, color=color, icon=icon)
            db.add(c)
            existing[name] = c
    db.flush()
    return existing


def _get_or_create_account(db: Session, user: models.User, name: str, **kwargs) -> models.Account:
    acc = db.query(models.Account).filter(models.Account.user_id == user.id, models.Account.name == name).first()
    if acc:
        # Kayıtta otomatik açılan boş hesap yeniden kullanılıyorsa açılış bakiyesini örnek veriye uydur
        acc.opening_balance = max(acc.opening_balance, kwargs.get("opening_balance", 0.0))
        return acc
    acc = models.Account(user_id=user.id, name=name, **kwargs)
    db.add(acc)
    db.flush()
    return acc


def populate_user_samples(db: Session, user: models.User) -> None:
    """Bir kullanıcıya örnek hesaplar, işlemler, bütçeler, hedefler ve portföyler ekler."""
    categories = ensure_system_categories(db)
    now = now_local()

    # ---------------------------------------------------------------- Hesaplar
    accounts = {
        "bank": _get_or_create_account(db, user, "Garanti Maaş Hesabı", account_type="BANK", currency="TRY",
                                       opening_balance=8000.0, description="Maaşın yattığı vadesiz hesap"),
        "cash": _get_or_create_account(db, user, "Nakit Cüzdan", account_type="CASH", currency="TRY",
                                       opening_balance=1500.0, description="Cüzdandaki nakit"),
        "cc": _get_or_create_account(db, user, "Bonus Kredi Kartı", account_type="CREDIT_CARD", currency="TRY",
                                     opening_balance=0.0, credit_limit=60000.0, description="Kredi kartı"),
        "usd": _get_or_create_account(db, user, "Dolar Birikim Hesabı", account_type="SAVINGS", currency="USD",
                                      opening_balance=2500.0, description="USD vadesiz birikim"),
    }

    # ------------------------------------------------------- Gelir / gider / transfer
    for offset in (2, 1, 0):
        factor = MONTH_FACTOR[offset]
        for tx_type, target, source, amount, day, frac, desc, months in MONTHLY_TEMPLATE:
            if offset not in months:
                continue
            when = _tx_datetime(offset, day, frac if frac is not None else 0.5)
            if tx_type == "TRANSFER":
                db.add(models.Transaction(
                    user_id=user.id, transaction_type="TRANSFER", account_id=accounts[source].id,
                    target_account_id=accounts[target].id, amount=amount, currency="TRY",
                    transaction_date=when, description=desc,
                ))
                continue
            acc = accounts[source]
            value = amount if (tx_type == "INCOME" or target == "Kira") else round(amount * factor, 2)
            db.add(models.Transaction(
                user_id=user.id, transaction_type=tx_type, account_id=acc.id,
                category_id=categories[target].id, amount=value, currency=acc.currency,
                transaction_date=when, description=desc,
            ))

    # ---------------------------------------------------------------- Bütçeler
    for cat_name, limit in [("Market", 10000), ("Yeme-İçme", 3000), ("Eğlence", 2500), ("Ulaşım", 3500)]:
        db.add(models.Budget(user_id=user.id, category_id=categories[cat_name].id,
                             year=now.year, month=now.month, limit_amount=limit, alert_threshold=80))
    py, pm = shift_month(now.year, now.month, -1)
    db.add(models.Budget(user_id=user.id, category_id=categories["Market"].id,
                         year=py, month=pm, limit_amount=10000, alert_threshold=80))

    # ---------------------------------------------------------------- Hedefler
    goals = [
        ("Acil Durum Fonu", 150000.0, 80000.0, 120, "6 aylık zorunlu gideri karşılayacak güvenli fon"),
        ("Yaz Tatili", 60000.0, 22000.0, 240, "Avrupa turu: uçak, otel ve harcamalar"),
        ("Yeni Laptop", 45000.0, 45000.0, 60, "Yazılım geliştirme için yeni bilgisayar"),
    ]
    created_goals = []
    for title, target, current, days, notes in goals:
        g = models.FinancialGoal(user_id=user.id, title=title, target_amount=target, current_amount=current,
                                 deadline=date.today() + timedelta(days=days), notes=notes)
        db.add(g)
        created_goals.append(g)
    db.flush()
    # Bu ay banka hesabından acil durum fonuna 5.000 TL aktarım
    emergency = created_goals[0]
    db.add(models.Transaction(
        user_id=user.id, transaction_type="TRANSFER", account_id=accounts["bank"].id, goal_id=emergency.id,
        amount=5000.0, currency="TRY", transaction_date=_tx_datetime(0, 16, 0.62),
        description="'Acil Durum Fonu' hedefine birikim",
    ))
    emergency.current_amount += 5000.0

    # ------------------------------------------------------- Portföyler ve varlıklar
    portfolios = {
        "crypto": models.Portfolio(user_id=user.id, name="Kripto Cüzdanım", description="Bitcoin, Ethereum ve Solana"),
        "stocks": models.Portfolio(user_id=user.id, name="BIST & ABD Hisseleri", description="Uzun vadeli hisse yatırımları"),
        "metals": models.Portfolio(user_id=user.id, name="Döviz & Altın", description="Değerli maden ve döviz birikimi"),
    }
    for key, p in list(portfolios.items()):
        exists = db.query(models.Portfolio).filter(models.Portfolio.user_id == user.id,
                                                   models.Portfolio.name == p.name).first()
        if exists:
            portfolios[key] = exists
        else:
            db.add(p)
    db.flush()

    holdings = [
        ("crypto", "BTCUSDT", 0.08, 64200.0), ("crypto", "ETHUSDT", 1.2, 2850.0), ("crypto", "SOLUSDT", 15.0, 124.0),
        ("stocks", "AAPL", 12.0, 205.0), ("stocks", "NVDA", 20.0, 112.5),
        ("stocks", "THYAO.IS", 150.0, 275.0), ("stocks", "ASELS.IS", 300.0, 56.0),
        ("metals", "GC=F", 1.5, 2480.0), ("metals", "USDTRY=X", 1500.0, 38.5),
    ]
    for key, symbol, qty, price in holdings:
        name, a_type, currency, _, _ = REFERENCE_PRICES[symbol]
        db.add(models.Asset(portfolio_id=portfolios[key].id, user_id=user.id, symbol=symbol, name=name,
                            asset_type=a_type, currency=currency, quantity=qty, average_buy_price=price))
        db.add(models.Transaction(
            user_id=user.id, transaction_type="BUY", portfolio_id=portfolios[key].id, symbol=symbol,
            quantity=qty, unit_price=price, amount=round(qty * price, 2), currency=currency,
            transaction_date=_tx_datetime(2, 6, 0.5), description=f"{name} ({symbol}) ilk alımı",
        ))
    db.commit()


def seed_database(db: Session) -> None:
    """Uygulama açılışında çağrılır; eksik başlangıç verilerini tamamlar (idempotent)."""
    ensure_system_categories(db)

    if not db.query(models.User).filter(models.User.email == ADMIN_USER_EMAIL).first():
        db.add(models.User(full_name="Sistem Yöneticisi", email=ADMIN_USER_EMAIL,
                           hashed_password=hash_password(ADMIN_USER_PASSWORD), role="ADMIN"))
    db.commit()

    demo = db.query(models.User).filter(models.User.email == DEMO_USER_EMAIL).first()
    if not demo:
        demo = models.User(full_name="Ahmet Yılmaz", email=DEMO_USER_EMAIL,
                           hashed_password=hash_password(DEMO_USER_PASSWORD), role="USER")
        db.add(demo)
        db.commit()
    has_data = db.query(models.Transaction).filter(models.Transaction.user_id == demo.id).first()
    if not has_data:
        populate_user_samples(db, demo)
        print("✓ Demo verileri yüklendi (demo@pocketpulse.com / password123)")


if __name__ == "__main__":
    from backend.app.database import Base, SessionLocal, engine

    if "--reset" in sys.argv:
        print("Veritabanı sıfırlanıyor...")
        Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        seed_database(session)
    print("✓ Veritabanı hazır.")
