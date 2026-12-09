"""Order business logic: checkout, vendor-wise splitting, commission and settlement.

Money rules (this is the part worth being able to explain):
  * Everything is Decimal, rounded to paise with ROUND_HALF_UP -- never float.
  * One checkout = one Order. Each OrderItem remembers its vendor, so the order is *split by
    vendor*: every vendor sees and manages only their own items.
  * For every (order, vendor) pair we store one Commission row:
        gross  = sum of that vendor's non-cancelled line totals
        fee    = gross * commission_rate / 100        (rate is frozen on the row at order time)
        payout = gross - fee
  * Cancelling an item restocks it, refunds it and recalculates that vendor's Commission row.
  * Settlement = marking a Commission as paid out to the vendor. It is only allowed once every
    item of that vendor in the order is delivered or cancelled.
"""
import uuid
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..models import Commission, Inventory, Order, OrderItem, Payment, Product, User, Vendor, utcnow
from ..schemas import CheckoutIn

CENT = Decimal("0.01")

# What a vendor may do next with an item. Anything else is rejected with 409.
TRANSITIONS: dict[str, set[str]] = {
    "placed": {"confirmed", "cancelled"},
    "confirmed": {"shipped", "cancelled"},
    "shipped": {"delivered"},
    "delivered": set(),
    "cancelled": set(),
}


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


def commission_split(gross: Decimal, rate_percent: Decimal) -> tuple[Decimal, Decimal]:
    """Return (platform_fee, vendor_payout) for a gross amount."""
    fee = money(gross * rate_percent / Decimal(100))
    return fee, money(gross - fee)


def derive_order_status(items: list[OrderItem]) -> str:
    """Customer-facing order status computed from its items."""
    live = [i.status for i in items if i.status != "cancelled"]
    if not live:
        return "cancelled"
    if all(s == "delivered" for s in live):
        return "delivered"
    if all(s == "placed" for s in live):
        return "placed"
    return "processing"


# --------------------------------------------------------------------------------------
# Checkout
# --------------------------------------------------------------------------------------
def checkout(db: Session, customer: User, payload: CheckoutIn) -> Order:
    # Merge duplicate lines of the same product so stock is checked against the total asked for.
    wanted: dict[int, int] = defaultdict(int)
    for line in payload.items:
        wanted[line.product_id] += line.quantity

    # 1) Lock the stock rows this checkout will decrement (Postgres; a no-op on SQLite), in product-id order so two
    #    carts holding the same products in opposite order can't deadlock. A checkout that has to wait gets the row
    #    back as the other buyer committed it, so it sees the reduced quantity and can't oversell.
    #    (Locking the *product* rows is not enough: checkout never updates them, so a waiting buyer would wake up
    #    with the stock it read before the other buyer committed. A 10-buyer race test caught exactly that.)
    db.scalars(
        select(Inventory).where(Inventory.product_id.in_(wanted.keys())).order_by(Inventory.product_id).with_for_update()
    ).all()
    # 2) Load the products. The Inventory objects locked above are reused from the session, so stock is current.
    products = (
        db.scalars(
            select(Product)
            .where(Product.id.in_(wanted.keys()))
            .options(joinedload(Product.vendor), joinedload(Product.inventory))
        )
        .unique()
        .all()
    )
    by_id = {p.id: p for p in products}

    problems: list[str] = []
    for pid, qty in wanted.items():
        p = by_id.get(pid)
        if p is None or not p.is_active or p.vendor.status != "approved":
            problems.append(f"Product {pid} is not available")
        elif p.inventory is None or p.inventory.quantity < qty:
            have = p.inventory.quantity if p.inventory else 0
            problems.append(f"Only {have} left of '{p.name}' (you asked for {qty})")
    if problems:
        raise HTTPException(status.HTTP_409_CONFLICT, "; ".join(problems))

    order = Order(customer_id=customer.id, shipping_address=payload.shipping_address.strip(), total_amount=Decimal(0))
    gross_by_vendor: dict[int, Decimal] = defaultdict(lambda: Decimal(0))

    for pid, qty in wanted.items():
        p = by_id[pid]
        line_total = money(p.price * qty)
        order.items.append(
            OrderItem(
                product_id=p.id,
                vendor_id=p.vendor_id,
                product_name=p.name,
                unit_price=money(p.price),
                quantity=qty,
                line_total=line_total,
                status="placed",
            )
        )
        p.inventory.quantity -= qty
        gross_by_vendor[p.vendor_id] += line_total

    order.total_amount = money(sum(gross_by_vendor.values(), Decimal(0)))

    vendors = {p.vendor_id: p.vendor for p in products}
    for vendor_id, gross in gross_by_vendor.items():
        rate = Decimal(vendors[vendor_id].commission_rate)
        fee, payout = commission_split(gross, rate)
        order.commissions.append(
            Commission(
                vendor_id=vendor_id,
                gross_amount=money(gross),
                commission_rate=rate,
                commission_amount=fee,
                vendor_payout=payout,
            )
        )

    paid_now = payload.payment_method == "mock_card"  # pretend gateway: card is captured instantly
    order.payment = Payment(
        method=payload.payment_method,
        status="paid" if paid_now else "pending",
        amount=order.total_amount,
        reference=("PAY-" if paid_now else "COD-") + uuid.uuid4().hex[:10].upper(),
    )

    db.add(order)
    db.commit()
    db.refresh(order)
    return order


# --------------------------------------------------------------------------------------
# Vendor updates an item's status
# --------------------------------------------------------------------------------------
def update_item_status(db: Session, vendor: Vendor, item_id: int, new_status: str) -> OrderItem:
    item = db.scalars(
        select(OrderItem)
        .where(OrderItem.id == item_id, OrderItem.vendor_id == vendor.id)  # vendors can't touch others' items
        .options(joinedload(OrderItem.order).joinedload(Order.items), joinedload(OrderItem.order).joinedload(Order.payment))
    ).unique().first()
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Order item not found")

    if new_status not in TRANSITIONS[item.status]:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Cannot move an item from '{item.status}' to '{new_status}'"
        )

    order = item.order
    item.status = new_status

    if new_status == "cancelled":
        _restock(db, item)
        _refund(order.payment, item.line_total)
        _recalculate_commission(db, order, vendor)
        order.total_amount = money(sum((i.line_total for i in order.items if i.status != "cancelled"), Decimal(0)))

    # Cash on delivery counts as collected once every item still in the order is delivered. That moment can come
    # from a cancel too: deliver item A, then cancel item B, and the order is complete.
    live = [i for i in order.items if i.status != "cancelled"]
    payment = order.payment
    if payment and payment.method == "cod" and payment.status == "pending" and live and all(i.status == "delivered" for i in live):
        payment.status = "paid"

    db.commit()
    db.refresh(item)
    return item


def _restock(db: Session, item: OrderItem) -> None:
    # Locked like checkout does, so a restock and a concurrent checkout can't overwrite each other's quantity.
    inv = db.scalars(select(Inventory).where(Inventory.product_id == item.product_id).with_for_update()).first()
    if inv is not None:
        inv.quantity += item.quantity


def _refund(payment: Payment | None, amount: Decimal) -> None:
    if payment is None:
        return
    if payment.status in {"paid", "partially_refunded"}:
        payment.refunded_amount = money(payment.refunded_amount + amount)
        payment.status = "refunded" if payment.refunded_amount >= payment.amount else "partially_refunded"
    else:  # cash on delivery, nothing collected yet: just reduce what is owed
        payment.amount = money(payment.amount - amount)


def _recalculate_commission(db: Session, order: Order, vendor: Vendor) -> None:
    row = next((c for c in order.commissions if c.vendor_id == vendor.id), None)
    if row is None:
        return
    gross = money(sum((i.line_total for i in order.items if i.vendor_id == vendor.id and i.status != "cancelled"), Decimal(0)))
    fee, payout = commission_split(gross, Decimal(row.commission_rate))
    row.gross_amount, row.commission_amount, row.vendor_payout = gross, fee, payout
    if gross == 0 and row.settlement_status == "pending":
        row.settlement_status = "void"


# --------------------------------------------------------------------------------------
# Settlement (admin)
# --------------------------------------------------------------------------------------
def settle_eligible(db: Session) -> tuple[int, Decimal, Decimal]:
    """Mark commissions as settled when all of that vendor's items in the order are finished."""
    rows = db.scalars(
        select(Commission)
        .where(Commission.settlement_status == "pending")
        .options(joinedload(Commission.order).joinedload(Order.items))
    ).unique().all()

    count, payout_total, fee_total = 0, Decimal(0), Decimal(0)
    for c in rows:
        mine = [i for i in c.order.items if i.vendor_id == c.vendor_id]
        finished = all(i.status in {"delivered", "cancelled"} for i in mine)
        if finished and any(i.status == "delivered" for i in mine):
            c.settlement_status = "settled"
            c.settled_at = utcnow()
            count += 1
            payout_total += c.vendor_payout
            fee_total += c.commission_amount
    db.commit()
    return count, money(payout_total), money(fee_total)
