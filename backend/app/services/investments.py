"""
Yatırım Hesaplamaları
=====================
  Güncel Değer   = Miktar × Canlı Fiyat
  Toplam Maliyet = Miktar × Ağırlıklı Ortalama Alış Fiyatı
  Kâr/Zarar      = Güncel Değer − Toplam Maliyet
  Kâr/Zarar %    = Kâr/Zarar ÷ Toplam Maliyet × 100

  Ağırlıklı ortalama (yeni alımda):
      yeni_ort = (Q_eski × P_eski + Q_yeni × P_yeni) ÷ (Q_eski + Q_yeni)

Farklı para birimlerindeki varlıklar (USD hisse, TRY hisse...) portföy toplamında
güncel kur ile TRY'ye çevrilerek toplanır.
"""
from typing import Dict, List, Tuple

from backend.app import models, schemas
from backend.app.services.common import money
from backend.app.services.market import get_quote, to_base


def to_asset_response(asset: models.Asset) -> schemas.AssetResponse:
    quote = get_quote(asset.symbol)
    if quote:
        price = float(quote["price"])
        source = quote["source"]
        change = float(quote.get("change_24h", 0.0))
    else:  # Fiyat alınamazsa maliyet fiyatı kullanılır ve bu açıkça belirtilir
        price, source, change = asset.average_buy_price, "COST", 0.0

    value = asset.quantity * price
    cost = asset.quantity * asset.average_buy_price
    pnl = value - cost
    pnl_pct = (pnl / cost * 100.0) if cost > 0 else 0.0

    return schemas.AssetResponse(
        id=asset.id,
        portfolio_id=asset.portfolio_id,
        symbol=asset.symbol,
        name=asset.name,
        asset_type=asset.asset_type,
        currency=asset.currency,
        quantity=round(asset.quantity, 8),
        average_buy_price=round(asset.average_buy_price, 6),
        current_price=price,
        price_source=source,
        change_24h=change,
        current_value=money(value),
        total_cost=money(cost),
        pnl_amount=money(pnl),
        pnl_percentage=round(pnl_pct, 2),
        current_value_in_base=money(to_base(value, asset.currency)),
        pnl_in_base=money(to_base(pnl, asset.currency)),
        updated_at=asset.updated_at,
    )


def portfolio_metrics(portfolio: models.Portfolio) -> Tuple[Dict[str, float], List[schemas.AssetResponse]]:
    assets = [to_asset_response(a) for a in portfolio.assets]
    total_value = sum(a.current_value_in_base for a in assets)
    total_cost = sum(to_base(a.total_cost, a.currency) for a in assets)
    total_pnl = total_value - total_cost
    metrics = {
        "asset_count": len(assets),
        "total_value": money(total_value),
        "total_cost": money(total_cost),
        "total_pnl": money(total_pnl),
        "total_pnl_percent": round((total_pnl / total_cost * 100.0) if total_cost > 0 else 0.0, 2),
    }
    return metrics, assets


def to_portfolio_response(portfolio: models.Portfolio, with_assets: bool = False):
    metrics, assets = portfolio_metrics(portfolio)
    base = dict(
        id=portfolio.id,
        name=portfolio.name,
        description=portfolio.description,
        created_at=portfolio.created_at,
        **metrics,
    )
    if with_assets:
        return schemas.PortfolioDetailResponse(**base, assets=assets)
    return schemas.PortfolioResponse(**base)
