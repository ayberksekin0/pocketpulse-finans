"""
Uygulama Ayarları
=================
Tüm yapılandırma değerleri tek bir yerde toplanır. Her değer bir ortam
değişkeni (environment variable) ile ezilebilir; böylece kod değiştirmeden
geliştirme / test / canlı (production) ortamları için farklı ayarlar kullanılabilir.
Ayarlar ayrıca proje kökündeki ".env" dosyasından da okunur (bkz. .env.example).
"""
import os

# backend/ klasörünün mutlak yolu
BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROJECT_ROOT = os.path.dirname(BACKEND_DIR)


def _load_dotenv(path: str) -> None:
    """Basit .env okuyucu (ek kütüphane gerektirmez). Ortamda zaten tanımlı değerleri ezmez."""
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv(os.path.join(PROJECT_ROOT, ".env"))

APP_NAME = "PocketPulse API"
APP_VERSION = "3.0.0"

# development | production
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").lower()
IS_PRODUCTION = ENVIRONMENT == "production"
PORT = int(os.getenv("PORT", "8001"))

# ----------------------------------------------------------------- Veritabanı
DEFAULT_DB_PATH = os.path.join(BACKEND_DIR, "pocketpulse.db")
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DEFAULT_DB_PATH}")

# Otomatik veritabanı yedeği (yalnızca SQLite)
BACKUP_DIR = os.getenv("BACKUP_DIR", os.path.join(BACKEND_DIR, "backups"))
BACKUP_INTERVAL_HOURS = float(os.getenv("BACKUP_INTERVAL_HOURS", "24"))
BACKUP_KEEP = int(os.getenv("BACKUP_KEEP", "7"))

# ------------------------------------------------------------ Kimlik doğrulama
_DEV_SECRET = "pocketpulse-gelistirme-anahtari-canli-ortamda-degistirin"
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", _DEV_SECRET)
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", str(60 * 24)))  # 24 saat

if IS_PRODUCTION and JWT_SECRET_KEY == _DEV_SECRET:
    raise RuntimeError(
        "Canlı ortamda (ENVIRONMENT=production) JWT_SECRET_KEY ortam değişkeni mutlaka ayarlanmalıdır."
    )

# Başarısız giriş denemesi sınırı (kaba kuvvet saldırılarına karşı)
LOGIN_MAX_FAILED_ATTEMPTS = int(os.getenv("LOGIN_MAX_FAILED_ATTEMPTS", "8"))
LOGIN_LOCK_SECONDS = int(os.getenv("LOGIN_LOCK_SECONDS", "300"))

# ---------------------------------------------------------------------- CORS
# Frontend'in ayrı bir adreste çalıştığı durumlar için izin verilen kaynaklar.
CORS_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8001,http://127.0.0.1:8001",
    ).split(",")
    if o.strip()
]

# ------------------------------------------------------------- Piyasa verisi
# MARKET_OFFLINE=1 → dış servislere (Binance / Yahoo) hiç istek atılmaz,
# yalnızca yerleşik referans fiyatlar kullanılır (otomatik testler için).
MARKET_OFFLINE = os.getenv("MARKET_OFFLINE", "0") == "1"
# Kripto fiyatları (tek toplu Binance isteği) kaç saniyede bir yenilensin
MARKET_FAST_REFRESH_SECONDS = int(os.getenv("MARKET_FAST_REFRESH_SECONDS", "30"))
# Döviz / altın / hisse fiyatları (Yahoo Finance) kaç saniyede bir yenilensin
MARKET_SLOW_REFRESH_SECONDS = int(os.getenv("MARKET_SLOW_REFRESH_SECONDS", "90"))
# Bu kadar saniye güncellenmeyen fiyat "canlı değil" olarak işaretlenir
MARKET_STALE_AFTER_SECONDS = int(os.getenv("MARKET_STALE_AFTER_SECONDS", "600"))
# Bir kaynağa ulaşılamazsa kaç saniye tekrar denenmez (devre kesici)
MARKET_SOURCE_COOLDOWN_SECONDS = 60
MARKET_HTTP_TIMEOUT = 4.0

# Tüm konsolide tutarlar bu para birimine çevrilir
BASE_CURRENCY = "TRY"

# ------------------------------------------------------------------ Demo veri
SEED_DEMO_DATA = os.getenv("SEED_DEMO_DATA", "1") == "1"
DEMO_USER_EMAIL = "demo@pocketpulse.com"
DEMO_USER_PASSWORD = os.getenv("DEMO_USER_PASSWORD", "password123")
ADMIN_USER_EMAIL = os.getenv("ADMIN_USER_EMAIL", "admin@pocketpulse.com")
ADMIN_USER_PASSWORD = os.getenv("ADMIN_USER_PASSWORD") or ""
if not ADMIN_USER_PASSWORD:
    if IS_PRODUCTION:
        # Canlı ortamda tahmin edilebilir şifre kullanılmaz: rastgele üretilir ve loglara bir kez yazılır
        import secrets
        ADMIN_USER_PASSWORD = secrets.token_urlsafe(12)
        print(f"[PocketPulse] ADMIN_USER_PASSWORD ayarlanmadı. Yönetici ({ADMIN_USER_EMAIL}) için üretilen şifre: "
              f"{ADMIN_USER_PASSWORD}  (yalnızca hesap ilk kez oluşturulurken geçerlidir)", flush=True)
    else:
        ADMIN_USER_PASSWORD = "admin123"

# Derlenmiş frontend (npm run build çıktısı)
FRONTEND_DIST = os.getenv("FRONTEND_DIST", os.path.join(PROJECT_ROOT, "frontend", "dist"))
