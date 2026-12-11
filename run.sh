#!/bin/bash
# ==============================================================================
# PocketPulse – Tek komutla başlatma
#
#   ./run.sh          → Web sitesi + API:  http://127.0.0.1:8001   (Swagger: /docs)
#   ./run.sh dev      → Geliştirme modu: API (8001, otomatik yeniden yükleme)
#                       + frontend (http://localhost:5173, anlık güncelleme)
#   ./run.sh build    → Frontend'i yeniden derler (frontend/dist)
#   ./run.sh test     → Tüm backend testlerini çalıştırır
#   ./run.sh reset    → Veritabanını sıfırlar ve demo verileri bugünün tarihiyle yükler
# ==============================================================================
set -e
cd "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

PY=backend/venv/bin/python

setup_backend() {
  if [ -x "$PY" ] && "$PY" -c "import fastapi, sqlalchemy" >/dev/null 2>&1; then
    return 0
  fi
  echo "• Python sanal ortamı hazırlanıyor..."
  if [ ! -x "$PY" ] || ! "$PY" -c "import sys" >/dev/null 2>&1; then
    rm -rf backend/venv
    python3 -m venv backend/venv
  fi
  "$PY" -m pip install -q --upgrade pip >/dev/null 2>&1 || true
  # psycopg2 yalnızca PostgreSQL için gerekir; kurulamazsa yerelde SQLite ile devam edilir
  if ! "$PY" -m pip install -q -r backend/requirements.txt; then
    echo "! PostgreSQL sürücüsü kurulamadı, SQLite ile devam ediliyor."
    grep -v psycopg2 backend/requirements.txt > backend/.req-sqlite.txt
    "$PY" -m pip install -q -r backend/.req-sqlite.txt
  fi
}

build_frontend() {
  if ! command -v npm >/dev/null 2>&1; then
    echo "! npm bulunamadı. Frontend derlenemedi (hazır derlenmiş sürüm kullanılacak)."
    return
  fi
  echo "• Frontend derleniyor..."
  (cd frontend && { [ -d node_modules/@fontsource/ibm-plex-sans ] || npm install --no-audit --no-fund; } && npm run build)
}

case "${1:-start}" in
  start)
    setup_backend
    [ -f frontend/dist/index.html ] || build_frontend
    echo ""
    echo "=========================================================="
    echo " 🌐 Web sitesi : http://127.0.0.1:8001"
    echo " 📚 Swagger    : http://127.0.0.1:8001/docs"
    echo " 🔑 Demo       : demo@pocketpulse.com / password123"
    echo " 🛡️  Yönetici   : admin@pocketpulse.com / admin123"
    echo " Durdurmak için CTRL + C"
    echo "=========================================================="
    exec "$PY" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001
    ;;
  dev)
    setup_backend
    "$PY" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001 --reload &
    API_PID=$!
    trap "kill $API_PID 2>/dev/null" EXIT INT TERM
    (cd frontend && { [ -d node_modules/@fontsource/ibm-plex-sans ] || npm install --no-audit --no-fund; } && npm run dev)
    ;;
  build) build_frontend ;;
  test)  setup_backend; "$PY" backend/test_api.py ;;
  reset) setup_backend; "$PY" -m backend.app.seed --reset ;;
  *) echo "Kullanım: ./run.sh [start|dev|build|test|reset]"; exit 1 ;;
esac
