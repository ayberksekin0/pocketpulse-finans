"""
Hata Yönetimi
=============
1) Uygulamaya özel hata sınıfları (NotFoundError, ConflictError ...)
2) Tüm hataları AYNI formatta döndüren global hata yakalayıcılar

Her hata yanıtı şu yapıdadır:
{
  "success": false,
  "status_code": 404,
  "error": "NOT_FOUND",
  "detail": "Hesap bulunamadı.",
  "path": "/api/accounts/99",
  "timestamp": "2026-10-18T09:30:00Z"
}
Doğrulama (422) hatalarında ek olarak alan bazlı "errors" listesi bulunur.
"""
import logging
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("pocketpulse")


# =============================================================== Hata sınıfları
class AppError(Exception):
    status_code = status.HTTP_400_BAD_REQUEST
    error_code = "BAD_REQUEST"

    def __init__(self, message: str, headers: Optional[Dict[str, str]] = None):
        super().__init__(message)
        self.message = message
        self.headers = headers


class BusinessRuleError(AppError):
    """400 – İstek geçerli formatta ama bir iş kuralını ihlal ediyor (ör. yetersiz bakiye)."""
    status_code = status.HTTP_400_BAD_REQUEST
    error_code = "BUSINESS_RULE_VIOLATION"


class UnauthorizedError(AppError):
    """401 – Kimlik doğrulanamadı (token yok / geçersiz / süresi dolmuş)."""
    status_code = status.HTTP_401_UNAUTHORIZED
    error_code = "UNAUTHORIZED"

    def __init__(self, message: str):
        super().__init__(message, headers={"WWW-Authenticate": "Bearer"})


class ForbiddenError(AppError):
    """403 – Kimlik doğrulandı ama bu işlem için yetki yok."""
    status_code = status.HTTP_403_FORBIDDEN
    error_code = "FORBIDDEN"


class NotFoundError(AppError):
    """404 – Kayıt bulunamadı (veya kullanıcıya ait değil)."""
    status_code = status.HTTP_404_NOT_FOUND
    error_code = "NOT_FOUND"

    def __init__(self, resource: str):
        super().__init__(f"{resource} bulunamadı.")


class TooManyRequestsError(AppError):
    """429 – Çok fazla deneme (ör. art arda hatalı şifre)."""
    status_code = 429
    error_code = "TOO_MANY_REQUESTS"


class ServiceUnavailableError(AppError):
    """503 – Dış veri kaynağına şu an ulaşılamıyor (ör. geçmiş fiyat verisi)."""
    status_code = 503
    error_code = "SERVICE_UNAVAILABLE"


class ConflictError(AppError):
    """409 – Çakışma (ör. aynı e-posta ile ikinci kayıt, kullanımda olan kaydı silme)."""
    status_code = status.HTTP_409_CONFLICT
    error_code = "CONFLICT"


# ================================================== Doğrulama mesajı çevirileri
def _translate_validation_error(err: Dict[str, Any]) -> str:
    """Pydantic'in İngilizce doğrulama mesajlarını Türkçeye çevirir."""
    t = err.get("type", "")
    ctx = err.get("ctx") or {}
    translations = {
        "missing": "Bu alan zorunludur.",
        "string_too_short": "En az {min_length} karakter olmalıdır.",
        "string_too_long": "En fazla {max_length} karakter olabilir.",
        "greater_than": "{gt} değerinden büyük olmalıdır.",
        "greater_than_equal": "{ge} veya daha büyük olmalıdır.",
        "less_than": "{lt} değerinden küçük olmalıdır.",
        "less_than_equal": "{le} veya daha küçük olmalıdır.",
        "int_parsing": "Geçerli bir tam sayı olmalıdır.",
        "int_from_float": "Ondalıksız bir tam sayı olmalıdır.",
        "float_parsing": "Geçerli bir sayı olmalıdır.",
        "bool_parsing": "true veya false olmalıdır.",
        "date_parsing": "Geçerli bir tarih olmalıdır (YYYY-AA-GG).",
        "date_from_datetime_parsing": "Geçerli bir tarih olmalıdır (YYYY-AA-GG).",
        "datetime_parsing": "Geçerli bir tarih-saat olmalıdır (YYYY-AA-GGTSS:DD:ss).",
        "datetime_from_date_parsing": "Geçerli bir tarih-saat olmalıdır (YYYY-AA-GGTSS:DD:ss).",
        "enum": "Geçersiz değer. İzin verilen değerler: {expected}.",
        "json_invalid": "İstek gövdesi geçerli bir JSON değil.",
        "model_attributes_type": "Geçerli bir JSON nesnesi gönderilmelidir.",
        "dict_type": "Geçerli bir JSON nesnesi gönderilmelidir.",
        "string_type": "Metin (string) olmalıdır.",
        "extra_forbidden": "Bu alan tanımlı değil.",
    }
    if t in translations:
        try:
            return translations[t].format(**ctx)
        except (KeyError, IndexError):
            return translations[t]
    if t == "value_error":
        msg = str(ctx.get("error", err.get("msg", "")))
        if "email" in msg.lower():
            return "Geçerli bir e-posta adresi giriniz."
        return msg.replace("Value error, ", "")
    return err.get("msg", "Geçersiz değer.")


def _error_body(request: Request, status_code: int, error: str, detail: str,
                errors: Optional[List[Dict[str, str]]] = None) -> Dict[str, Any]:
    body: Dict[str, Any] = {
        "success": False,
        "status_code": status_code,
        "error": error,
        "detail": detail,
        "path": request.url.path,
        "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if errors is not None:
        body["errors"] = errors
    return body


HTTP_ERROR_CODES = {
    400: "BAD_REQUEST", 401: "UNAUTHORIZED", 403: "FORBIDDEN", 404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED", 409: "CONFLICT", 422: "VALIDATION_ERROR", 429: "TOO_MANY_REQUESTS",
}


# ================================================================ Yakalayıcılar
def register_exception_handlers(app: FastAPI) -> None:

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(request, exc.status_code, exc.error_code, exc.message),
            headers=exc.headers,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        detail = exc.detail
        if exc.status_code == 404 and detail == "Not Found":
            detail = "İstenen uç nokta (endpoint) bulunamadı."
        elif exc.status_code == 405:
            detail = f"Bu uç nokta {request.method} metodunu desteklemiyor."
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_body(request, exc.status_code,
                                HTTP_ERROR_CODES.get(exc.status_code, "HTTP_ERROR"), str(detail)),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        errors = []
        for err in exc.errors():
            loc = [str(p) for p in err.get("loc", []) if p != "body"]
            errors.append({
                "field": ".".join(loc) or "body",
                "message": _translate_validation_error(err),
            })
        return JSONResponse(
            status_code=422,
            content=_error_body(request, 422, "VALIDATION_ERROR",
                                "Gönderilen veriler doğrulanamadı. Lütfen alanları kontrol edin.", errors),
        )

    @app.exception_handler(IntegrityError)
    async def integrity_error_handler(request: Request, exc: IntegrityError):
        logger.warning("IntegrityError: %s", exc.orig)
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=_error_body(request, 409, "CONFLICT",
                                "Kayıt veritabanı kısıtlarıyla çakışıyor (benzersiz alan veya ilişkili kayıt)."),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Beklenmeyen hata: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_error_body(request, 500, "INTERNAL_SERVER_ERROR",
                                "Beklenmeyen bir sunucu hatası oluştu. Lütfen daha sonra tekrar deneyin."),
        )
