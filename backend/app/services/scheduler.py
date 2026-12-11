"""
Arka Plan Görevleri
===================
Sunucu açıkken tek bir arka plan iş parçacığı (thread) şu işleri yapar:
  • Kripto fiyatlarını yenile    → her MARKET_FAST_REFRESH_SECONDS (varsayılan 30 sn)
  • Döviz/altın/hisse yenile     → her MARKET_SLOW_REFRESH_SECONDS (varsayılan 90 sn)
  • Mini grafikleri yenile       → 10 dakikada bir (son 1 günün fiyat seyri)
  • Fiyat alarmlarını kontrol et → 15 sn'de bir (bellekteki fiyatlarla, dış istek yok)
  • Veritabanı yedeği al         → her BACKUP_INTERVAL_HOURS (varsayılan 24 saat)

API istekleri bu görevleri beklemez; fiyatlar her zaman bellekten anında okunur.
"""
import logging
import threading
import time

from backend.app.config import (
    BACKUP_INTERVAL_HOURS, MARKET_FAST_REFRESH_SECONDS, MARKET_OFFLINE, MARKET_SLOW_REFRESH_SECONDS,
)
from backend.app.services import alerts, backup, history, market

logger = logging.getLogger("pocketpulse.scheduler")

_stop_event = threading.Event()
_thread = None


def _loop() -> None:
    next_fast = next_slow = 0.0
    next_spark = time.time() + 20  # ilk fiyatlar geldikten sonra
    next_alerts = time.time() + 10
    next_backup = time.time() + 60  # ilk yedek, açılıştan 1 dk sonra (gerekirse)
    while not _stop_event.is_set():
        now = time.time()
        try:
            if not MARKET_OFFLINE and now >= next_fast:
                market.refresh_crypto()
                next_fast = now + MARKET_FAST_REFRESH_SECONDS
            if not MARKET_OFFLINE and now >= next_slow:
                market.refresh_others()
                next_slow = now + MARKET_SLOW_REFRESH_SECONDS
            if now >= next_alerts:
                alerts.check_all_alerts()
                next_alerts = now + 15
            if not MARKET_OFFLINE and now >= next_spark:
                history.refresh_sparklines()
                next_spark = now + history.SPARK_REFRESH_SECONDS
            if now >= next_backup:
                backup.create_backup_if_due()
                next_backup = now + 3600  # saatte bir kontrol; yedek günde bir alınır
        except Exception as exc:  # görev asla çökmemeli
            logger.warning("Arka plan görevi hatası: %s", exc)
        _stop_event.wait(5)


def start() -> None:
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop_event.clear()
    _thread = threading.Thread(target=_loop, name="pocketpulse-scheduler", daemon=True)
    _thread.start()
    logger.info(
        "Arka plan görevleri başladı (kripto %ss, diğer piyasalar %ss, yedek %s saatte bir).",
        MARKET_FAST_REFRESH_SECONDS, MARKET_SLOW_REFRESH_SECONDS, BACKUP_INTERVAL_HOURS,
    )


def stop() -> None:
    _stop_event.set()
    if _thread:
        _thread.join(timeout=10)
