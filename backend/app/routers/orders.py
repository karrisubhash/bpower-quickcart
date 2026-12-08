"""Customer side of ordering: checkout and order history."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import Order, OrderItem, User
from ..schemas import CheckoutIn, OrderOut
from ..security import require_roles
from ..serializers import order_out
from ..services import orders as order_service

router = APIRouter(prefix="/api/orders", tags=["orders"])

_customer = require_roles("customer")
_load = (
    joinedload(Order.items).joinedload(OrderItem.vendor),
    joinedload(Order.payment),
    joinedload(Order.customer),
)


@router.post("/checkout", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def checkout(body: CheckoutIn, user: User = Depends(_customer), db: Session = Depends(get_db)):
    order = order_service.checkout(db, user, body)
    order = db.scalars(select(Order).where(Order.id == order.id).options(*_load)).unique().one()
    return order_out(order)


@router.get("", response_model=list[OrderOut])
def my_orders(user: User = Depends(_customer), db: Session = Depends(get_db)):
    rows = (
        db.scalars(select(Order).where(Order.customer_id == user.id).options(*_load).order_by(Order.id.desc()))
        .unique()
        .all()
    )
    return [order_out(o) for o in rows]


@router.get("/{order_id}", response_model=OrderOut)
def get_order(order_id: int, user: User = Depends(_customer), db: Session = Depends(get_db)):
    order = db.scalars(
        select(Order).where(Order.id == order_id, Order.customer_id == user.id).options(*_load)
    ).unique().first()
    if order is None:  # also covers "someone else's order": we don't reveal it exists
        raise HTTPException(404, "Order not found")
    return order_out(order)
