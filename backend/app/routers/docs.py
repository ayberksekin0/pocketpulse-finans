"""
Swagger dokümantasyonunda her uç noktanın hangi hata kodlarını
döndürebileceğini (ve örnek yanıtını) göstermek için kullanılan yardımcı.

Örnek:  @router.post("", responses=errors(400, 404, 409))
"""
from typing import Any, Dict

from backend.app.schemas import ErrorResponse, ValidationErrorResponse

_DESCRIPTIONS = {
    400: "İş kuralı ihlali (ör. yetersiz bakiye, geçersiz işlem)",
    401: "Kimlik doğrulanamadı – token eksik, geçersiz veya süresi dolmuş",
    403: "Yetki yok – bu işlem için gerekli role/izne sahip değilsiniz",
    404: "Kayıt bulunamadı (veya size ait değil)",
    409: "Çakışma – benzersiz alan tekrarı veya kullanımda olan kayıt",
    422: "Doğrulama hatası – gönderilen alanlar kurallara uymuyor",
    503: "Dış veri kaynağına (Binance / Yahoo Finance) şu an ulaşılamıyor",
}

_EXAMPLES = {
    400: ("BUSINESS_RULE_VIOLATION",
          "Yetersiz bakiye: 'Nakit Cüzdan' hesabının bakiyesi bu işlem sonrasında -350,00 TRY olacaktı. "
          "Bakiye 0'ın altına düşemez."),
    401: ("UNAUTHORIZED", "Bu işlem için giriş yapmanız gerekiyor. 'Authorization: Bearer <token>' başlığı eksik."),
    403: ("FORBIDDEN", "Bu işlem yalnızca yönetici (ADMIN) rolündeki kullanıcılar tarafından yapılabilir."),
    404: ("NOT_FOUND", "Kayıt bulunamadı."),
    409: ("CONFLICT", "Bu isimde bir kayıt zaten mevcut."),
    422: ("VALIDATION_ERROR", "Gönderilen veriler doğrulanamadı. Lütfen alanları kontrol edin."),
    503: ("SERVICE_UNAVAILABLE", "Geçmiş fiyat verisine şu an ulaşılamıyor. İnternet bağlantısını kontrol edip tekrar deneyin."),
}


def _example(code: int) -> Dict[str, Any]:
    error, detail = _EXAMPLES[code]
    body: Dict[str, Any] = {
        "success": False,
        "status_code": code,
        "error": error,
        "detail": detail,
        "path": "/api/...",
        "timestamp": "2026-10-21T09:30:00Z",
    }
    if code == 422:
        body["errors"] = [{"field": "amount", "message": "0 değerinden büyük olmalıdır."}]
    return body


def errors(*codes: int) -> Dict[int, Dict[str, Any]]:
    result: Dict[int, Dict[str, Any]] = {}
    for code in codes:
        model = ValidationErrorResponse if code == 422 else ErrorResponse
        result[code] = {
            "model": model,
            "description": _DESCRIPTIONS.get(code, "Hata"),
            "content": {"application/json": {"example": _example(code)}},
        }
    return result


# Kimlik doğrulama gerektiren tüm router'lara eklenen ortak hata yanıtları
AUTH_ERRORS = errors(401, 403, 422)
