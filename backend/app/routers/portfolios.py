"""
Yatırım Portföyü Uç Noktaları  –  /api/portfolios
"""
from typing import List

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.app import models, schemas
from backend.app.database import get_db
from backend.app.exceptions import ConflictError
from backend.app.routers.docs import AUTH_ERRORS, errors
from backend.app.security import get_current_user
from backend.app.services.common import get_owned_or_404
from backend.app.services.investments import to_portfolio_response

router = APIRouter(prefix="/api/portfolios", tags=["Yatırım Portföyleri"], responses=AUTH_ERRORS)


def _get_portfolio(db: Session, user: models.User, portfolio_id: int) -> models.Portfolio:
    return get_owned_or_404(db, models.Portfolio, portfolio_id, user, "Portföy")


def _ensure_unique_name(db: Session, user: models.User, name: str, exclude_id: int = None) -> None:
    q = db.query(models.Portfolio).filter(
        models.Portfolio.user_id == user.id, func.lower(models.Portfolio.name) == name.lower()
    )
    if exclude_id is not None:
        q = q.filter(models.Portfolio.id != exclude_id)
    if q.first():
        raise ConflictError(f"'{name}' adında bir portföyünüz zaten mevcut.")


@router.get("", response_model=List[schemas.PortfolioResponse], summary="Portföylerimi listele")
def list_portfolios(db: Session = Depends(get_db), current_user: models.User = Depends(get_current_user)):
    """Her portföyün güncel değeri, maliyeti ve kâr/zararı **canlı fiyatlarla, TRY cinsinden** hesaplanır."""
    portfolios = db.query(models.Portfolio).filter(models.Portfolio.user_id == current_user.id) \
        .order_by(models.Portfolio.id).all()
    return [to_portfolio_response(p) for p in portfolios]


@router.post("", response_model=schemas.PortfolioResponse, status_code=status.HTTP_201_CREATED,
             summary="Portföy oluştur", responses=errors(409))
def create_portfolio(data: schemas.PortfolioCreate, db: Session = Depends(get_db),
                     current_user: models.User = Depends(get_current_user)):
    _ensure_unique_name(db, current_user, data.name)
    portfolio = models.Portfolio(user_id=current_user.id, name=data.name, description=data.description)
    db.add(portfolio)
    db.commit()
    db.refresh(portfolio)
    return to_portfolio_response(portfolio)


@router.get("/{portfolio_id}", response_model=schemas.PortfolioDetailResponse,
            summary="Portföy detayı (varlıklarıyla birlikte)", responses=errors(404))
def get_portfolio(portfolio_id: int, db: Session = Depends(get_db),
                  current_user: models.User = Depends(get_current_user)):
    return to_portfolio_response(_get_portfolio(db, current_user, portfolio_id), with_assets=True)


@router.put("/{portfolio_id}", response_model=schemas.PortfolioResponse,
            summary="Portföyü tamamen güncelle (PUT)", responses=errors(404, 409))
def replace_portfolio(portfolio_id: int, data: schemas.PortfolioReplace, db: Session = Depends(get_db),
                      current_user: models.User = Depends(get_current_user)):
    portfolio = _get_portfolio(db, current_user, portfolio_id)
    _ensure_unique_name(db, current_user, data.name, exclude_id=portfolio.id)
    portfolio.name, portfolio.description = data.name, data.description
    db.commit()
    db.refresh(portfolio)
    return to_portfolio_response(portfolio)


@router.patch("/{portfolio_id}", response_model=schemas.PortfolioResponse,
              summary="Portföyü kısmen güncelle (PATCH)", responses=errors(404, 409))
def update_portfolio(portfolio_id: int, data: schemas.PortfolioUpdate, db: Session = Depends(get_db),
                     current_user: models.User = Depends(get_current_user)):
    portfolio = _get_portfolio(db, current_user, portfolio_id)
    if data.name is not None:
        _ensure_unique_name(db, current_user, data.name, exclude_id=portfolio.id)
        portfolio.name = data.name
    if data.description is not None:
        portfolio.description = data.description
    db.commit()
    db.refresh(portfolio)
    return to_portfolio_response(portfolio)


@router.delete("/{portfolio_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Portföyü sil",
               responses=errors(404, 409))
def delete_portfolio(
    portfolio_id: int,
    force: bool = Query(False, description="true: içinde varlık olsa bile sil"),
    db: Session = Depends(get_db),
    current_user: models.User = Depends(get_current_user),
):
    """İçinde varlık bulunan portföy, `force=true` verilmedikçe silinmez (**409**)."""
    portfolio = _get_portfolio(db, current_user, portfolio_id)
    if portfolio.assets and not force:
        raise ConflictError(
            f"'{portfolio.name}' portföyünde {len(portfolio.assets)} varlık var. Önce varlıkları satın/silin "
            "veya force=true ile silin."
        )
    db.delete(portfolio)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
