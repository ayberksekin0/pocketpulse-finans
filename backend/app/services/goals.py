"""
Finansal Hedef İş Kuralları
===========================
  • İlerleme  = biriken / hedef × 100 (en fazla %100 gösterilir)
  • Durum     : biriken ≥ hedef → COMPLETED, tarih geçti → OVERDUE, aksi halde ACTIVE
  • Aylık gereken birikim = kalan tutar / kalan ay sayısı
  • Birikim hızı = biriken / hedefin oluşturulmasından bu yana geçen ay (en az 1 ay)
  • Tahmini tamamlanma = bugün + kalan / günlük hız;  zamanında mı = tahmin ≤ son tarih
"""
import math
from datetime import timedelta

from backend.app import models, schemas
from backend.app.enums import GoalStatus
from backend.app.services.common import money, today


def to_response(goal: models.FinancialGoal) -> schemas.GoalResponse:
    remaining = max(goal.target_amount - goal.current_amount, 0.0)
    progress = (goal.current_amount / goal.target_amount * 100.0) if goal.target_amount > 0 else 0.0
    days_left = (goal.deadline - today()).days

    if remaining <= 0.005:
        status = GoalStatus.COMPLETED
        monthly = 0.0
    elif days_left < 0:
        status = GoalStatus.OVERDUE
        monthly = remaining
    else:
        status = GoalStatus.ACTIVE
        months_left = max(1, math.ceil(days_left / 30))
        monthly = remaining / months_left

    # Birikim hızına göre tahmin
    months_since = max(1.0, (today() - goal.created_at.date()).days / 30.0)
    pace = goal.current_amount / months_since
    projected = None
    on_track = None
    if status == GoalStatus.COMPLETED:
        on_track = True
    elif pace > 0:
        days_needed = remaining / (pace / 30.0)
        if days_needed < 365 * 50:
            projected = today() + timedelta(days=math.ceil(days_needed))
            on_track = projected <= goal.deadline

    return schemas.GoalResponse(
        id=goal.id,
        title=goal.title,
        target_amount=money(goal.target_amount),
        current_amount=money(goal.current_amount),
        remaining_amount=money(remaining),
        deadline=goal.deadline,
        notes=goal.notes,
        created_at=goal.created_at,
        progress_percentage=round(min(progress, 100.0), 2),
        days_left=days_left,
        status=status,
        monthly_required_saving=money(monthly),
        monthly_pace=money(pace),
        projected_completion_date=projected,
        on_track=on_track,
    )
