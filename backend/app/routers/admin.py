"""Administrator API: approve vendors, manage products & categories, see all orders, settle payouts."""
import re
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import Category, Commission, Order, OrderItem, Product, User, Vendor
from ..schemas import (
    AdminStats,
    CategoryIn,
    CategoryOut,
    CommissionOut,
    CommissionRateIn,
    OrderOut,
    ProductOut,
    SettlementResult,
    VendorOut,
)
from ..security import require_roles
from ..serializers import commission_out, order_out, product_out
from ..services import orders as order_service

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_roles("admin"))])


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


# ---- dashboard ------------------------------------------------------------------------
@router.get("/stats", response_model=AdminStats)
def stats(db: Session = Depends(get_db)):
    def count(stmt):
        return db.scalar(stmt) or 0

    live = db.scalars(select(Commission).where(Commission.settlement_status != "void")).all()
    return AdminStats(
        customers=count(select(func.count()).select_from(User).where(User.role == "customer")),
        vendors_total=count(select(func.count()).select_from(Vendor)),
        vendors_pending=count(select(func.count()).select_from(Vendor).where(Vendor.status == "pending")),
        products=count(select(func.count()).select_from(Product)),
        orders=count(select(func.count()).select_from(Order)),
        gross_sales=float(sum((c.gross_amount for c in live), Decimal(0))),
        platform_commission=float(sum((c.commission_amount for c in live), Decimal(0))),
    )


# ---- vendors --------------------------------------------------------------------------
def _vendor_out(v: Vendor, product_count: int) -> VendorOut:
    return VendorOut(
        id=v.id,
        shop_name=v.shop_name,
        description=v.description,
        status=v.status,
        commission_rate=float(v.commission_rate),
        owner_name=v.user.full_name,
        owner_email=v.user.email,
        product_count=product_count,
        created_at=v.created_at,
    )


@router.get("/vendors", response_model=list[VendorOut])
def list_vendors(status_filter: str | None = None, db: Session = Depends(get_db)):
    stmt = select(Vendor).options(joinedload(Vendor.user)).order_by(Vendor.id)
    if status_filter:
        stmt = stmt.where(Vendor.status == status_filter)
    vendors = db.scalars(stmt).unique().all()
    counts = dict(db.execute(select(Product.vendor_id, func.count()).group_by(Product.vendor_id)).all())
    return [_vendor_out(v, counts.get(v.id, 0)) for v in vendors]


def _set_vendor_status(db: Session, vendor_id: int, new_status: str) -> VendorOut:
    v = db.scalars(select(Vendor).where(Vendor.id == vendor_id).options(joinedload(Vendor.user))).first()
    if v is None:
        raise HTTPException(404, "Vendor not found")
    v.status = new_status
    db.commit()
    n = db.scalar(select(func.count()).select_from(Product).where(Product.vendor_id == v.id)) or 0
    return _vendor_out(v, n)


@router.post("/vendors/{vendor_id}/approve", response_model=VendorOut)
def approve_vendor(vendor_id: int, db: Session = Depends(get_db)):
    return _set_vendor_status(db, vendor_id, "approved")


@router.post("/vendors/{vendor_id}/reject", response_model=VendorOut)
def reject_vendor(vendor_id: int, db: Session = Depends(get_db)):
    return _set_vendor_status(db, vendor_id, "rejected")


@router.patch("/vendors/{vendor_id}/commission", response_model=VendorOut)
def set_commission(vendor_id: int, body: CommissionRateIn, db: Session = Depends(get_db)):
    """Applies to *future* orders only: existing Commission rows keep the rate they were created with."""
    v = db.scalars(select(Vendor).where(Vendor.id == vendor_id).options(joinedload(Vendor.user))).first()
    if v is None:
        raise HTTPException(404, "Vendor not found")
    v.commission_rate = Decimal(str(body.commission_rate))
    db.commit()
    n = db.scalar(select(func.count()).select_from(Product).where(Product.vendor_id == v.id)) or 0
    return _vendor_out(v, n)


# ---- products -------------------------------------------------------------------------
_PRODUCT_LOAD = (joinedload(Product.vendor), joinedload(Product.category), joinedload(Product.inventory))


@router.get("/products", response_model=list[ProductOut])
def all_products(db: Session = Depends(get_db)):
    rows = db.scalars(select(Product).options(*_PRODUCT_LOAD).order_by(Product.id.desc())).unique().all()
    return [product_out(p) for p in rows]


@router.patch("/products/{product_id}/active", response_model=ProductOut)
def toggle_product(product_id: int, is_active: bool, db: Session = Depends(get_db)):
    p = db.scalars(select(Product).where(Product.id == product_id).options(*_PRODUCT_LOAD)).first()
    if p is None:
        raise HTTPException(404, "Product not found")
    p.is_active = is_active
    db.commit()
    return product_out(p)


@router.delete("/products/{product_id}")
def delete_product(product_id: int, db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if p is None:
        raise HTTPException(404, "Product not found")
    if db.scalar(select(func.count()).select_from(OrderItem).where(OrderItem.product_id == p.id)):
        p.is_active = False  # has order history: archive instead of deleting
        db.commit()
        return {"deleted": False, "archived": True}
    db.delete(p)
    db.commit()
    return {"deleted": True, "archived": False}


# ---- categories -----------------------------------------------------------------------
@router.post("/categories", response_model=CategoryOut, status_code=status.HTTP_201_CREATED)
def create_category(body: CategoryIn, db: Session = Depends(get_db)):
    name = body.name.strip()
    if db.scalars(select(Category).where(func.lower(Category.name) == name.lower())).first():
        raise HTTPException(409, "Category already exists")
    cat = Category(name=name, slug=_slug(name))
    db.add(cat)
    db.commit()
    return cat


@router.put("/categories/{category_id}", response_model=CategoryOut)
def rename_category(category_id: int, body: CategoryIn, db: Session = Depends(get_db)):
    cat = db.get(Category, category_id)
    if cat is None:
        raise HTTPException(404, "Category not found")
    name = body.name.strip()
    clash = db.scalars(select(Category).where(func.lower(Category.name) == name.lower(), Category.id != category_id)).first()
    if clash:
        raise HTTPException(409, "Category already exists")
    cat.name, cat.slug = name, _slug(name)
    db.commit()
    return cat


@router.delete("/categories/{category_id}")
def delete_category(category_id: int, db: Session = Depends(get_db)):
    cat = db.get(Category, category_id)
    if cat is None:
        raise HTTPException(404, "Category not found")
    if db.scalar(select(func.count()).select_from(Product).where(Product.category_id == category_id)):
        raise HTTPException(409, "Category still has products; move or remove them first")
    db.delete(cat)
    db.commit()
    return {"deleted": True}


# ---- orders / commissions / settlement ------------------------------------------------
@router.get("/orders", response_model=list[OrderOut])
def all_orders(db: Session = Depends(get_db)):
    rows = (
        db.scalars(
            select(Order)
            .options(joinedload(Order.items).joinedload(OrderItem.vendor), joinedload(Order.payment), joinedload(Order.customer))
            .order_by(Order.id.desc())
        )
        .unique()
        .all()
    )
    return [order_out(o, include_customer=True) for o in rows]


@router.get("/commissions", response_model=list[CommissionOut])
def commissions(db: Session = Depends(get_db)):
    rows = db.scalars(select(Commission).options(joinedload(Commission.vendor)).order_by(Commission.id.desc())).all()
    return [commission_out(c) for c in rows]


@router.post("/settlements/run", response_model=SettlementResult)
def run_settlement(db: Session = Depends(get_db)):
    count, payout, fee = order_service.settle_eligible(db)
    return SettlementResult(settled_count=count, total_vendor_payout=float(payout), total_commission=float(fee))
