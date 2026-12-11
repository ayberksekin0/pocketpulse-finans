"""
Fiyat Alarmları  –  /api/alerts
"Bitcoin 100.000 $'ın üstüne çıkınca" ya da "gram altın 3.500 TL'nin altına inince" haber ver.
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from backend.app import models, schemas
from backend.app.database import get_db
from backend.app.enums import AlertStatus
from backend.app.routers.docs import AUTH_ERRORS, errors
from backend.app.security import get_current_user
from backend.app.services import alerts as alert_service
from backend.app.services.common import get_owned_or_404

router = APIRouter(prefix="/api/alerts", tags=["Fiyat Alarmları"], responses=AUTH_ERRORS)


@router.get("", response_model=List[schemas.AlertResponse], summary="Alarmlarımı listele")
def list_alerts(
    status_filter: Optional[AlertStatus] = Query(None, alias="status", description="ACTIVE, TRIGGERED veya PAUSED"),
    db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user),
):
    """Her alarm için güncel fiyat ve hedefe kalan uzaklık (%) da döner. Liste açılırken alarmlar yeniden kontrol edilir."""
    alert_service.check_alerts(db, current_user.id)
    rows = db.query(models.PriceAlert).filter(models.PriceAlert.user_id == current_user.id) \
        .order_by(models.PriceAlert.created_at.desc(), models.PriceAlert.id.desc()).all()
    result = [alert_service.to_response(a) for a in rows]
    return [r for r in result if status_filter is None or r.status == status_filter]


@router.post("", response_model=schemas.AlertResponse, status_code=status.HTTP_201_CREATED,
             summary="Yeni fiyat alarmı kur", responses=errors(400, 404, 409))
def create_alert(data: schemas.AlertCreate, db: Session = Depends(get_db),
                 current_user: models.User = Depends(get_current_user)):
    """
    - Bilinmeyen sembol → **404**
    - ABOVE için hedef güncel fiyatın üstünde, BELOW için altında olmalı → aksi halde **400**
    - Aynı sembol/koşul/hedefle ikinci aktif alarm → **409**
    """
    return alert_service.to_response(alert_service.create(db, current_user, data))


@router.get("/notifications", response_model=List[schemas.AlertResponse], summary="Okunmamış alarm bildirimleri")
def notifications(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    """Tetiklenmiş ama kullanıcıya henüz gösterilmemiş alarmlar (arayüz bunları bildirim olarak gösterir)."""
    alert_service.check_alerts(db, current_user.id)
    rows = db.query(models.PriceAlert).filter(
        models.PriceAlert.user_id == current_user.id, models.PriceAlert.triggered_at.isnot(None),
        models.PriceAlert.seen.is_(False),
    ).order_by(models.PriceAlert.triggered_at.desc()).all()
    return [alert_service.to_response(a) for a in rows]


@router.post("/notifications/read", summary="Bildirimleri okundu işaretle")
def mark_notifications_read(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    count = db.query(models.PriceAlert).filter(
        models.PriceAlert.user_id == current_user.id, models.PriceAlert.triggered_at.isnot(None),
        models.PriceAlert.seen.is_(False),
    ).update({models.PriceAlert.seen: True}, synchronize_session=False)
    db.commit()
    return {"detail": f"{count} bildirim okundu olarak işaretlendi.", "count": count}


@router.get("/{alert_id}", response_model=schemas.AlertResponse, summary="Alarm detayı", responses=errors(404))
def get_alert(alert_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    return alert_service.to_response(get_owned_or_404(db, models.PriceAlert, alert_id, current_user, "Alarm"))


@router.patch("/{alert_id}", response_model=schemas.AlertResponse, summary="Alarmı güncelle / durdur / yeniden başlat",
              responses=errors(400, 404))
def update_alert(alert_id: int, data: schemas.AlertUpdate, db: Session = Depends(get_db),
                 current_user: models.User = Depends(get_current_user)):
    """
    Hedef fiyat ya da koşul değişirse, veya tetiklenmiş/durdurulmuş alarm `is_active: true` ile yeniden
    başlatılırsa kurallar güncel fiyata göre tekrar kontrol edilir (**400**).
    """
    alert = get_owned_or_404(db, models.PriceAlert, alert_id, current_user, "Alarm")
    return alert_service.to_response(alert_service.update(db, alert, data))


@router.delete("/{alert_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Alarmı sil", responses=errors(404))
def delete_alert(alert_id: int, db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    alert = get_owned_or_404(db, models.PriceAlert, alert_id, current_user, "Alarm")
    db.delete(alert)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
