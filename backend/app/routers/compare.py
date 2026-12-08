"""Price-comparison API (Task 1): search products, compare platform prices, highlight the cheapest."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import CatalogItem, Platform, ProductPrice, User
from ..schemas import CompareItemOut, CompareResponse, PlatformPriceOut
from ..security import require_roles
from ..services import collector

router = APIRouter(prefix="/api/compare", tags=["price-comparison"])


def _discount_pct(price, mrp) -> float | None:
    if mrp and mrp > price:
        return round(float((mrp - price) / mrp * 100), 1)
    return None


def build_item(item: CatalogItem, platforms: set[str] | None, in_stock_only: bool) -> CompareItemOut | None:
    rows = [
        p
        for p in item.prices
        if (not platforms or p.platform.slug in platforms) and (p.in_stock or not in_stock_only)
    ]
    if not rows:
        return None

    available = [p.price for p in rows if p.in_stock]
    lowest = min(available) if available else None  # "lowest AVAILABLE price": out-of-stock never wins
    prices = [
        PlatformPriceOut(
            platform=p.platform.name,
            platform_slug=p.platform.slug,
            color=p.platform.color,
            delivery_minutes=p.platform.delivery_minutes,
            price=float(p.price),
            mrp=float(p.mrp) if p.mrp else None,
            discount_pct=_discount_pct(p.price, p.mrp),
            in_stock=p.in_stock,
            last_updated=p.fetched_at,
            is_lowest=p.in_stock and lowest is not None and p.price == lowest,
            listing_name=p.listing_name,
        )
        for p in sorted(rows, key=lambda r: (not r.in_stock, r.price))  # cheapest in-stock first
    ]
    highest = max(available) if available else None
    return CompareItemOut(
        id=item.id,
        name=item.name,
        brand=item.brand,
        category=item.category,
        size_label=item.size_label,
        image_url=item.image_url,
        prices=prices,
        lowest_price=float(lowest) if lowest is not None else None,
        lowest_platform=next((x.platform for x in prices if x.is_lowest), None),
        max_savings=float(highest - lowest) if lowest is not None and highest is not None else 0.0,
        last_updated=max(p.fetched_at for p in rows),
    )


@router.get("/search", response_model=CompareResponse)
def search(
    q: str | None = Query(default=None, max_length=100, description="product / brand / category"),
    platforms: str | None = Query(default=None, description="comma separated platform slugs, e.g. blinkit,zepto"),
    in_stock_only: bool = False,
    min_price: float | None = Query(default=None, ge=0),
    max_price: float | None = Query(default=None, ge=0),
    sort: Literal["price_asc", "price_desc", "savings", "name"] = "price_asc",
    limit: int = Query(default=60, ge=1, le=200),
    db: Session = Depends(get_db),
):
    stmt = select(CatalogItem).options(joinedload(CatalogItem.prices).joinedload(ProductPrice.platform))
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(CatalogItem.name.ilike(like) | CatalogItem.brand.ilike(like) | CatalogItem.category.ilike(like))
    items = db.scalars(stmt).unique().all()

    wanted = {s.strip().lower() for s in platforms.split(",") if s.strip()} if platforms else None
    results = [r for it in items if (r := build_item(it, wanted, in_stock_only)) is not None]

    # Price filters / sorting use the derived "lowest available price", so they run after the
    # per-item computation (the catalogue is small; with millions of rows this would move into SQL).
    if min_price is not None:
        results = [r for r in results if r.lowest_price is not None and r.lowest_price >= min_price]
    if max_price is not None:
        results = [r for r in results if r.lowest_price is not None and r.lowest_price <= max_price]

    no_price_last = float("inf")
    if sort == "price_asc":
        results.sort(key=lambda r: (r.lowest_price if r.lowest_price is not None else no_price_last, r.name))
    elif sort == "price_desc":
        results.sort(key=lambda r: (-(r.lowest_price if r.lowest_price is not None else -1), r.name))
    elif sort == "savings":
        results.sort(key=lambda r: (-r.max_savings, r.name))
    else:
        results.sort(key=lambda r: r.name.lower())

    newest = db.scalar(select(func.max(ProductPrice.fetched_at)))
    return CompareResponse(items=results[:limit], total=len(results), last_refreshed=newest)


@router.get("/platforms")
def list_platforms(db: Session = Depends(get_db)):
    return [{"slug": p.slug, "name": p.name, "color": p.color, "delivery_minutes": p.delivery_minutes} for p in db.scalars(select(Platform).order_by(Platform.id))]


@router.get("/status")
def status(db: Session = Depends(get_db)):
    """Freshness per platform + the result of the last collector run."""
    rows = db.execute(
        select(Platform.slug, Platform.name, func.count(ProductPrice.id), func.max(ProductPrice.fetched_at))
        .join(ProductPrice, ProductPrice.platform_id == Platform.id, isouter=True)
        .group_by(Platform.id)
        .order_by(Platform.id)
    ).all()
    return {
        "platforms": [
            {"slug": slug, "name": name, "listings": n, "last_updated": last} for slug, name, n, last in rows
        ],
        "last_run": collector.last_run() or None,
    }


@router.post("/refresh")
def refresh(_: User = Depends(require_roles("admin")), db: Session = Depends(get_db)):
    """Admin-only: run the collectors now (the same job the scheduler runs)."""
    summary = collector.refresh_all(db)
    if all("error" in v for v in summary.values()):
        raise HTTPException(502, {"message": "All platforms failed to refresh", "platforms": summary})
    return {"refreshed_at": datetime.now().astimezone(), "platforms": summary}
