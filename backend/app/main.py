"""
PocketPulse – Kişisel Finans Yönetimi REST API
==============================================
Uygulamanın giriş noktası. Burada:
  • FastAPI uygulaması ve Swagger (OpenAPI) dokümantasyonu yapılandırılır,
  • CORS ve güvenlik başlıkları ayarlanır,
  • global hata yakalayıcılar ve tüm router'lar kaydedilir,
  • açılışta tablolar oluşturulur, demo veriler yüklenir ve canlı fiyat görevi başlar,
  • derlenmiş frontend (frontend/dist) varsa aynı adresten sunulur.

Çalıştırma (proje kök klasöründen):
    backend/venv/bin/uvicorn backend.app.main:app --port 8001
Web sitesi:       http://127.0.0.1:8001
Swagger arayüzü:  http://127.0.0.1:8001/docs
"""
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.openapi.docs import get_swagger_ui_html, get_swagger_ui_oauth2_redirect_html
from fastapi.responses import FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from backend.app import schemas
from backend.app.config import (
    APP_NAME, APP_VERSION, CORS_ORIGINS, ENVIRONMENT, FRONTEND_DIST, MARKET_OFFLINE, PORT, SEED_DEMO_DATA,
)
from backend.app.database import Base, SessionLocal, engine
from backend.app.services import market as market_service
from backend.app.services import scheduler
from backend.app.exceptions import NotFoundError, register_exception_handlers
from backend.app.routers import (
    accounts, admin, alerts, assets, auth, budgets, categories, dashboard, goals, market, portfolios, reports,
    transactions,
)

logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    if SEED_DEMO_DATA:
        from backend.app.seed import seed_database
        with SessionLocal() as db:
            seed_database(db)
    # Son bilinen gerçek fiyatları yükle, ardından arka plan yenileme görevini başlat
    loaded = market_service.load_from_database()
    logging.getLogger("pocketpulse").info("Veritabanından %s piyasa fiyatı yüklendi.", loaded)
    scheduler.start()
    yield
    scheduler.stop()


API_DESCRIPTION = """
Kişisel finans yönetimi REST API'si: hesaplar, gelir-gider, bütçeler, birikim hedefleri ve yatırım portföyü.

**🔐 Giriş (JWT):** 1) `POST /api/auth/login` → Execute → yanıttaki **access_token** değerini kopyalayın.
2) Aşağıdaki yeşil **Authorize 🔓** butonuna tıklayın → token'ı **Value** kutusuna yapıştırın → **Authorize**.
Demo: `demo@pocketpulse.com` / `password123` · Yönetici: `admin@pocketpulse.com` / `admin123`

<details>
<summary><b>📋 Veri modelleri ve HTTP durum kodları (tıklayın)</b></summary>

**8 iş tablosu (entity) + fiyat önbelleği:** `User` · `Account` · `Category` · `Transaction` · `Budget` · `FinancialGoal` · `Portfolio` · `Asset` (+ `MarketPrice`)

| Kod | Anlamı |
|---|---|
| 200 | Başarılı okuma / güncelleme |
| 201 | Kayıt oluşturuldu |
| 204 | Kayıt silindi (gövde yok) |
| 400 | İş kuralı ihlali (ör. yetersiz bakiye) |
| 401 | Giriş yapılmamış / token geçersiz |
| 403 | Yetki yok (ör. normal kullanıcının admin uç noktasına erişmesi) |
| 404 | Kayıt bulunamadı |
| 409 | Çakışma (ör. aynı e-posta, kullanımdaki kategoriyi silme) |
| 422 | Doğrulama hatası (eksik / hatalı alan) |
| 500 | Beklenmeyen sunucu hatası |

Tüm hata yanıtları aynı formattadır: `{success, status_code, error, detail, path, timestamp}`

</details>
"""

TAGS_METADATA = [
    {"name": "Kimlik Doğrulama", "description": "Kayıt, giriş (JWT), profil ve şifre işlemleri."},
    {"name": "Hesaplar", "description": "Nakit, banka, birikim ve kredi kartı hesapları; bakiyeler ve transferler."},
    {"name": "Kategoriler", "description": "Gelir/gider kategorileri. Sistem kategorilerini yalnızca ADMIN değiştirebilir."},
    {"name": "Gelir & Gider İşlemleri", "description": "Gelir ve gider kayıtları; filtreleme, sayfalama ve nakit akışı özeti."},
    {"name": "Bütçeler", "description": "Kategori bazlı aylık harcama limitleri ve uyarılar."},
    {"name": "Finansal Hedefler", "description": "Birikim hedefleri, ilerleme takibi, para ekleme/çekme."},
    {"name": "Yatırım Portföyleri", "description": "Portföy yönetimi; canlı fiyatlarla değer ve kâr/zarar hesabı."},
    {"name": "Yatırım Varlıkları", "description": "Varlık alım/satımı, ağırlıklı ortalama maliyet, gerçekleşen kâr/zarar."},
    {"name": "Piyasa Verileri", "description": "Binance & Yahoo Finance canlı fiyatları, döviz çevirici (herkese açık)."},
    {"name": "Fiyat Alarmları", "description": "Fiyat hedefin üstüne çıkınca / altına inince bildirim (arka planda kontrol edilir)."},
    {"name": "Raporlar & Analiz", "description": "Aylık rapor, trend, kategori dağılımı; Excel ve PDF dışa aktarma."},
    {"name": "Genel Bakış (Dashboard)", "description": "Net değer, finansal durum özeti ve otomatik içgörüler."},
    {"name": "Yönetici (Admin)", "description": "Yalnızca ADMIN rolü: kullanıcı yönetimi, sistem istatistikleri."},
    {"name": "Sistem", "description": "Sağlık kontrolü."},
]

SWAGGER_UI_PARAMETERS = {
    "persistAuthorization": True,    # sayfa yenilense de token hatırlanır
    "docExpansion": "none",          # bölümler kapalı başlar, daha düzenli görünür
    "displayRequestDuration": True,
    "filter": True,
    "tryItOutEnabled": True,
    "defaultModelsExpandDepth": 0,
}

app = FastAPI(
    title=f"{APP_NAME} – Kişisel Finans Yönetimi",
    description=API_DESCRIPTION,
    version=APP_VERSION,
    openapi_tags=TAGS_METADATA,
    lifespan=lifespan,
    docs_url=None,  # Swagger sayfası aşağıda, internetsiz de çalışacak şekilde tanımlanır
)

# ------------------------------------------------ Swagger arayüzü (çevrimdışı)
# Swagger'ın JS/CSS dosyaları proje içinde (backend/app/static/swagger) bulunur;
# böylece internet olmasa da /docs sayfası açılır.
SWAGGER_STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", "swagger")
app.mount("/swagger-static", StaticFiles(directory=SWAGGER_STATIC_DIR), name="swagger-static")


@app.get("/docs", include_in_schema=False)
def swagger_ui():
    return get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=f"{APP_NAME} – Swagger",
        swagger_js_url="/swagger-static/swagger-ui-bundle.js",
        swagger_css_url="/swagger-static/swagger-ui.css",
        swagger_favicon_url="/swagger-static/favicon-32x32.png",
        oauth2_redirect_url="/docs/oauth2-redirect",
        swagger_ui_parameters=SWAGGER_UI_PARAMETERS,
    )


@app.get("/docs/oauth2-redirect", include_in_schema=False)
def swagger_ui_redirect():
    return get_swagger_ui_oauth2_redirect_html()

@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Temel güvenlik başlıkları (tarayıcıya yönelik)."""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


app.add_middleware(GZipMiddleware, minimum_size=1024)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

register_exception_handlers(app)

for r in (auth, accounts, categories, transactions, budgets, goals, portfolios, assets,
          market, alerts, reports, dashboard, admin):
    app.include_router(r.router)


@app.get("/api/health", response_model=schemas.HealthResponse, tags=["Sistem"], summary="Sağlık kontrolü")
def health_check():
    """API'nin ve veritabanı bağlantısının çalıştığını doğrular."""
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception:
        db_status = "unavailable"
    return {
        "status": "ok" if db_status == "connected" else "degraded",
        "database": db_status,
        "market_mode": "offline-reference" if MARKET_OFFLINE else "live",
        "version": APP_VERSION,
        "environment": ENVIRONMENT,
        "server_time": datetime.now().replace(microsecond=0).isoformat(),
    }


# --------------------------------------------------- Web sitesi (frontend)
# frontend/dist (npm run build çıktısı) varsa web sitesi aynı adresten sunulur:
#   http://127.0.0.1:8001       → web sitesi
#   http://127.0.0.1:8001/docs  → Swagger
# Derlenmiş frontend yoksa ana sayfa Swagger'a yönlendirilir.
FRONTEND_INDEX = os.path.join(FRONTEND_DIST, "index.html")
if os.path.isdir(os.path.join(FRONTEND_DIST, "assets")):
    app.mount("/assets", StaticFiles(directory=os.path.join(FRONTEND_DIST, "assets")), name="frontend-assets")


@app.get("/{full_path:path}", include_in_schema=False)
def frontend(full_path: str):
    if full_path.startswith("api/") or full_path == "api":
        raise NotFoundError("İstenen uç nokta (endpoint)")
    if not os.path.isfile(FRONTEND_INDEX):
        return RedirectResponse(url="/docs")
    candidate = os.path.realpath(os.path.join(FRONTEND_DIST, full_path))
    if full_path and candidate.startswith(os.path.realpath(FRONTEND_DIST) + os.sep) and os.path.isfile(candidate):
        return FileResponse(candidate)
    # Tek sayfa uygulaması: tüm diğer yollar index.html'e gider (React Router yönetir)
    return FileResponse(FRONTEND_INDEX, headers={"Cache-Control": "no-cache"})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("backend.app.main:app", host="0.0.0.0", port=PORT)
