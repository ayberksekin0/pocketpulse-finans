"""
Otomatik Veritabanı Yedeği (SQLite)
===================================
SQLite'ın çevrimiçi yedekleme özelliğiyle (uygulama çalışırken, kilitlemeden)
backend/backups/ klasörüne tarihli yedek alınır. Son BACKUP_KEEP adet yedek saklanır.
"""
import glob
import logging
import os
import sqlite3
import time
from datetime import datetime
from typing import Dict, List, Optional

from backend.app.config import BACKUP_DIR, BACKUP_INTERVAL_HOURS, BACKUP_KEEP
from backend.app.database import sqlite_file_path

logger = logging.getLogger("pocketpulse.backup")
_PREFIX = "pocketpulse-"


def list_backups() -> List[Dict[str, object]]:
    files = sorted(glob.glob(os.path.join(BACKUP_DIR, f"{_PREFIX}*.db")), reverse=True)
    return [
        {"file": os.path.basename(f), "size_bytes": os.path.getsize(f),
         "created_at": datetime.fromtimestamp(os.path.getmtime(f)).replace(microsecond=0).isoformat()}
        for f in files
    ]


def create_backup() -> Optional[Dict[str, object]]:
    """Hemen bir yedek alır. SQLite dışındaki veritabanlarında None döner."""
    db_path = sqlite_file_path()
    if not db_path or not os.path.exists(db_path):
        return None
    os.makedirs(BACKUP_DIR, exist_ok=True)
    target = os.path.join(BACKUP_DIR, f"{_PREFIX}{datetime.now().strftime('%Y%m%d-%H%M%S')}.db")
    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(target)
    try:
        with dst:
            src.backup(dst)
    finally:
        dst.close()
        src.close()
    _cleanup()
    logger.info("Veritabanı yedeği alındı: %s", target)
    return {"file": os.path.basename(target), "size_bytes": os.path.getsize(target),
            "created_at": datetime.now().replace(microsecond=0).isoformat()}


def create_backup_if_due() -> None:
    files = sorted(glob.glob(os.path.join(BACKUP_DIR, f"{_PREFIX}*.db")))
    if files and time.time() - os.path.getmtime(files[-1]) < BACKUP_INTERVAL_HOURS * 3600:
        return
    create_backup()


def _cleanup() -> None:
    files = sorted(glob.glob(os.path.join(BACKUP_DIR, f"{_PREFIX}*.db")))
    for old in files[:-BACKUP_KEEP] if BACKUP_KEEP > 0 else []:
        try:
            os.remove(old)
        except OSError:
            pass
