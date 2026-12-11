"""
Veritabanı Bağlantısı
=====================
SQLAlchemy motoru (engine), oturum fabrikası (SessionLocal) ve tüm ORM
modellerinin miras aldığı Base sınıfı burada tanımlanır.

Desteklenen veritabanları:
  • SQLite      (varsayılan, tek dosya: backend/pocketpulse.db)  – geliştirme ve küçük kurulumlar
  • PostgreSQL  (DATABASE_URL=postgresql://...)                  – canlı ortam / bulut

SQLite ayarları (veri güvenliği için):
  • foreign_keys=ON      → ilişkisel bütünlük kuralları uygulanır
  • journal_mode=WAL     → okuma ve yazma aynı anda yapılabilir, çökmeye dayanıklı
  • synchronous=FULL     → her kayıt diske yazıldıktan sonra onaylanır (veri kaybı olmaz)
  • busy_timeout=5000    → eşzamanlı yazmalarda 5 sn beklenir, hata verilmez
"""
import os
from typing import Optional

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker

from backend.app.config import DATABASE_URL as _RAW_DATABASE_URL


def _normalize_url(url: str) -> str:
    """
    Bulut sağlayıcıları PostgreSQL adresini "postgres://..." biçiminde verir;
    SQLAlchemy "postgresql+psycopg2://..." bekler.
    """
    if url.startswith("postgres://"):
        return "postgresql+psycopg2://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


DATABASE_URL = _normalize_url(_RAW_DATABASE_URL)
IS_SQLITE = DATABASE_URL.startswith("sqlite")

if IS_SQLITE:
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False, "timeout": 15},
        pool_pre_ping=True,
    )
else:
    # PostgreSQL (canlı ortam): bağlantı havuzu ve kopan bağlantıların otomatik yenilenmesi
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=5, max_overflow=10, pool_recycle=1800)

if IS_SQLITE:
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=FULL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def sqlite_file_path() -> Optional[str]:
    """SQLite kullanılıyorsa veritabanı dosyasının yolunu döndürür."""
    if not IS_SQLITE:
        return None
    path = make_url(DATABASE_URL).database
    return os.path.abspath(path) if path and path != ":memory:" else None


def get_db():
    """
    Her HTTP isteği için ayrı bir veritabanı oturumu açar (FastAPI dependency).
    İstek sırasında hata oluşursa yapılan tüm değişiklikler geri alınır (rollback).
    """
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()
