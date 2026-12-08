"""Turn ORM rows into the API response models."""
from .models import Commission, Order, OrderItem, Product, User
from .schemas import (
    CommissionOut,
    OrderItemOut,
    OrderOut,
    PaymentOut,
    ProductOut,
    UserOut,
)
from .services.orders import derive_order_status


def user_out(user: User) -> UserOut:
    vendor = user.vendor
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        vendor_status=vendor.status if vendor else None,
        shop_name=vendor.shop_name if vendor else None,
    )


def product_out(p: Product) -> ProductOut:
    stock = p.inventory.quantity if p.inventory else 0
    return ProductOut(
        id=p.id,
        name=p.name,
        description=p.description,
        image_url=p.image_url,
        price=float(p.price),
        category_id=p.category_id,
        category_name=p.category.name,
        vendor_id=p.vendor_id,
        vendor_name=p.vendor.shop_name,
        stock=stock,
        in_stock=stock > 0,
        is_active=p.is_active,
        created_at=p.created_at,
    )


def order_item_out(i: OrderItem) -> OrderItemOut:
    return OrderItemOut(
        id=i.id,
        product_id=i.product_id,
        product_name=i.product_name,
        vendor_id=i.vendor_id,
        vendor_name=i.vendor.shop_name,
        unit_price=float(i.unit_price),
        quantity=i.quantity,
        line_total=float(i.line_total),
        status=i.status,
    )


def order_out(o: Order, include_customer: bool = False) -> OrderOut:
    pay = o.payment
    return OrderOut(
        id=o.id,
        status=derive_order_status(o.items),
        total_amount=float(o.total_amount),
        shipping_address=o.shipping_address,
        created_at=o.created_at,
        customer_name=o.customer.full_name if include_customer else None,
        items=[order_item_out(i) for i in o.items],
        payment=PaymentOut(
            method=pay.method,
            status=pay.status,
            amount=float(pay.amount),
            refunded_amount=float(pay.refunded_amount),
            reference=pay.reference,
        )
        if pay
        else None,
    )


def commission_out(c: Commission) -> CommissionOut:
    return CommissionOut(
        id=c.id,
        order_id=c.order_id,
        vendor_id=c.vendor_id,
        vendor_name=c.vendor.shop_name,
        gross_amount=float(c.gross_amount),
        commission_rate=float(c.commission_rate),
        commission_amount=float(c.commission_amount),
        vendor_payout=float(c.vendor_payout),
        settlement_status=c.settlement_status,
        settled_at=c.settled_at,
    )
