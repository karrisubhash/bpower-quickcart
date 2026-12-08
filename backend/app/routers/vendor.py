"""Vendor dashboard API: manage own products + stock, see and progress own orders, see earnings."""
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import Category, Commission, Inventory, Order, OrderItem, Product, User, Vendor
from ..schemas import EarningsOut, ProductIn, ProductOut, ProductUpdate, StatusUpdate, VendorOrderItemOut
from ..security import require_roles
from ..serializers import product_out
from ..services import orders as order_service

router = APIRouter(prefix="/api/vendor", tags=["vendor"])


def current_vendor(user: User = Depends(require_roles("vendor")), db: Session = Depends(get_db)) -> Vendor:
    vendor = db.scalars(select(Vendor).where(Vendor.user_id == user.id)).first()
    if vendor is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "No vendor profile for this account")
    return vendor


def approved_vendor(vendor: Vendor = Depends(current_vendor)) -> Vendor:
    if vendor.status != "approved":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, f"Your shop is '{vendor.status}'. You can sell once an admin approves it."
        )
    return vendor


def _own_product(db: Session, vendor: Vendor, product_id: int) -> Product:
    p = db.scalars(
        select(Product)
        .where(Product.id == product_id, Product.vendor_id == vendor.id)  # ownership check
        .options(joinedload(Product.vendor), joinedload(Product.category), joinedload(Product.inventory))
    ).first()
    if p is None:
        raise HTTPException(404, "Product not found")
    return p


def _check_category(db: Session, category_id: int) -> None:
    if db.get(Category, category_id) is None:
        raise HTTPException(422, "Unknown category_id")


@router.get("/me")
def vendor_profile(vendor: Vendor = Depends(current_vendor)):
    return {
        "id": vendor.id,
        "shop_name": vendor.shop_name,
        "description": vendor.description,
        "status": vendor.status,
        "commission_rate": float(vendor.commission_rate),
    }


# ---- products -------------------------------------------------------------------------
@router.get("/products", response_model=list[ProductOut])
def my_products(vendor: Vendor = Depends(current_vendor), db: Session = Depends(get_db)):
    rows = (
        db.scalars(
            select(Product)
            .where(Product.vendor_id == vendor.id)
            .options(joinedload(Product.vendor), joinedload(Product.category), joinedload(Product.inventory))
            .order_by(Product.id.desc())
        )
        .unique()
        .all()
    )
    return [product_out(p) for p in rows]


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(body: ProductIn, vendor: Vendor = Depends(approved_vendor), db: Session = Depends(get_db)):
    _check_category(db, body.category_id)
    p = Product(
        vendor_id=vendor.id,
        category_id=body.category_id,
        name=body.name.strip(),
        description=body.description.strip(),
        image_url=body.image_url or None,
        price=order_service.money(body.price),
    )
    p.inventory = Inventory(quantity=body.quantity)
    db.add(p)
    db.commit()
    return product_out(_own_product(db, vendor, p.id))


@router.put("/products/{product_id}", response_model=ProductOut)
def update_product(
    product_id: int, body: ProductUpdate, vendor: Vendor = Depends(approved_vendor), db: Session = Depends(get_db)
):
    p = _own_product(db, vendor, product_id)
    data = body.model_dump(exclude_unset=True)
    if "category_id" in data and data["category_id"] is not None:
        _check_category(db, data["category_id"])
    if "quantity" in data and data["quantity"] is not None:
        p.inventory.quantity = data.pop("quantity")
    data.pop("quantity", None)
    for field, value in data.items():
        if value is None and field != "image_url":
            continue  # null for a required field = "leave unchanged"
        setattr(p, field, order_service.money(value) if field == "price" else value)
    db.commit()
    return product_out(_own_product(db, vendor, product_id))


@router.delete("/products/{product_id}")
def delete_product(product_id: int, vendor: Vendor = Depends(approved_vendor), db: Session = Depends(get_db)):
    """Hard-delete if the product was never ordered; otherwise archive it (keep order history intact)."""
    p = _own_product(db, vendor, product_id)
    ordered = db.scalar(select(func.count()).select_from(OrderItem).where(OrderItem.product_id == p.id))
    if ordered:
        p.is_active = False
        db.commit()
        return {"deleted": False, "archived": True}
    db.delete(p)
    db.commit()
    return {"deleted": True, "archived": False}


# ---- orders ---------------------------------------------------------------------------
@router.get("/orders", response_model=list[VendorOrderItemOut])
def my_order_items(vendor: Vendor = Depends(current_vendor), db: Session = Depends(get_db)):
    """Vendor-wise view: only this vendor's items, newest first."""
    rows = (
        db.scalars(
            select(OrderItem)
            .where(OrderItem.vendor_id == vendor.id)
            .options(joinedload(OrderItem.order).joinedload(Order.customer), joinedload(OrderItem.vendor))
            .order_by(OrderItem.id.desc())
        )
        .unique()
        .all()
    )
    return [
        VendorOrderItemOut(
            id=i.id,
            order_id=i.order_id,
            product_id=i.product_id,
            product_name=i.product_name,
            vendor_id=i.vendor_id,
            vendor_name=i.vendor.shop_name,
            unit_price=float(i.unit_price),
            quantity=i.quantity,
            line_total=float(i.line_total),
            status=i.status,
            customer_name=i.order.customer.full_name,
            shipping_address=i.order.shipping_address,
            created_at=i.order.created_at,
            allowed_next=sorted(order_service.TRANSITIONS[i.status]),
        )
        for i in rows
    ]


@router.patch("/order-items/{item_id}/status", response_model=VendorOrderItemOut)
def set_item_status(
    item_id: int, body: StatusUpdate, vendor: Vendor = Depends(approved_vendor), db: Session = Depends(get_db)
):
    item = order_service.update_item_status(db, vendor, item_id, body.status)
    db.refresh(item, attribute_names=["order"])
    return VendorOrderItemOut(
        id=item.id,
        order_id=item.order_id,
        product_id=item.product_id,
        product_name=item.product_name,
        vendor_id=item.vendor_id,
        vendor_name=vendor.shop_name,
        unit_price=float(item.unit_price),
        quantity=item.quantity,
        line_total=float(item.line_total),
        status=item.status,
        customer_name=item.order.customer.full_name,
        shipping_address=item.order.shipping_address,
        created_at=item.order.created_at,
        allowed_next=sorted(order_service.TRANSITIONS[item.status]),
    )


# ---- earnings -------------------------------------------------------------------------
@router.get("/earnings", response_model=EarningsOut)
def earnings(vendor: Vendor = Depends(current_vendor), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Commission).where(Commission.vendor_id == vendor.id, Commission.settlement_status != "void")
    ).all()
    zero = Decimal(0)
    gross = sum((c.gross_amount for c in rows), zero)
    fee = sum((c.commission_amount for c in rows), zero)
    net = sum((c.vendor_payout for c in rows), zero)
    settled = sum((c.vendor_payout for c in rows if c.settlement_status == "settled"), zero)
    return EarningsOut(
        gross=float(gross), commission=float(fee), net_payout=float(net), pending_payout=float(net - settled), settled_payout=float(settled)
    )
