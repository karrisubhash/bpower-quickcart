"""Public marketplace browsing: categories and product listing / details (no login needed)."""
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import Category, Inventory, Product, Vendor
from ..schemas import CategoryOut, ProductOut, ProductPage
from ..serializers import product_out

router = APIRouter(prefix="/api", tags=["shop"])


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return db.scalars(select(Category).order_by(Category.name)).all()


def _visible_products():
    """Only active products whose vendor is approved are shown to shoppers."""
    return (
        select(Product)
        .join(Vendor, Product.vendor_id == Vendor.id)
        .where(Product.is_active.is_(True), Vendor.status == "approved")
    )


@router.get("/products", response_model=ProductPage)
def list_products(
    q: str | None = Query(default=None, max_length=100, description="search in name/description"),
    category_id: int | None = None,
    vendor_id: int | None = None,
    min_price: float | None = Query(default=None, ge=0),
    max_price: float | None = Query(default=None, ge=0),
    in_stock: bool = False,
    sort: Literal["newest", "price_asc", "price_desc", "name"] = "newest",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=12, ge=1, le=50),
    db: Session = Depends(get_db),
):
    stmt = _visible_products()
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(Product.name.ilike(like) | Product.description.ilike(like))
    if category_id:
        stmt = stmt.where(Product.category_id == category_id)
    if vendor_id:
        stmt = stmt.where(Product.vendor_id == vendor_id)
    if min_price is not None:
        stmt = stmt.where(Product.price >= min_price)
    if max_price is not None:
        stmt = stmt.where(Product.price <= max_price)
    if in_stock:
        stmt = stmt.join(Inventory, Inventory.product_id == Product.id).where(Inventory.quantity > 0)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order_by = {
        "newest": Product.created_at.desc(),
        "price_asc": Product.price.asc(),
        "price_desc": Product.price.desc(),
        "name": Product.name.asc(),
    }[sort]
    rows = (
        db.scalars(
            stmt.options(joinedload(Product.vendor), joinedload(Product.category), joinedload(Product.inventory))
            .order_by(order_by, Product.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    return ProductPage(items=[product_out(p) for p in rows], total=total, page=page, page_size=page_size)


@router.get("/products/{product_id}", response_model=ProductOut)
def get_product(product_id: int, db: Session = Depends(get_db)):
    p = db.scalars(
        _visible_products()
        .where(Product.id == product_id)
        .options(joinedload(Product.vendor), joinedload(Product.category), joinedload(Product.inventory))
    ).first()
    if p is None:
        raise HTTPException(404, "Product not found")
    return product_out(p)
