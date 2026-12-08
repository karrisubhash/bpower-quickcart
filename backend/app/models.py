"""Database schema.

Two logical areas share one database:

  Marketplace (Task 2 / 3):  User, Vendor, Category, Product, Inventory, Order, OrderItem,
                             Payment, Commission
  Price comparison (Task 1): Platform, CatalogItem, ProductPrice
"""
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class UTCDateTime(TypeDecorator):
    """Stores naive UTC in the DB and always hands back timezone-aware UTC datetimes,
    so the JSON we send ends with +00:00 and browsers parse it correctly."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        return None if value is None else value.replace(tzinfo=timezone.utc)


Money = Numeric(10, 2)

# --------------------------------------------------------------------------------------
# Marketplace
# --------------------------------------------------------------------------------------
ROLES = ("customer", "vendor", "admin")
VENDOR_STATUSES = ("pending", "approved", "rejected")
ORDER_ITEM_STATUSES = ("placed", "confirmed", "shipped", "delivered", "cancelled")


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="customer")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    vendor: Mapped["Vendor | None"] = relationship(back_populates="user", uselist=False)
    orders: Mapped[list["Order"]] = relationship(back_populates="customer")


class Vendor(Base):
    __tablename__ = "vendors"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), unique=True)
    shop_name: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|approved|rejected
    commission_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("10.00"))  # percent
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    user: Mapped[User] = relationship(back_populates="vendor")
    products: Mapped[list["Product"]] = relationship(back_populates="vendor")


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True)

    products: Mapped[list["Product"]] = relationship(back_populates="category")


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), index=True)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"), index=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    price: Mapped[Decimal] = mapped_column(Money)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    vendor: Mapped[Vendor] = relationship(back_populates="products")
    category: Mapped[Category] = relationship(back_populates="products")
    inventory: Mapped["Inventory"] = relationship(
        back_populates="product", uselist=False, cascade="all, delete-orphan"
    )


class Inventory(Base):
    __tablename__ = "inventory"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), unique=True)
    quantity: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)

    product: Mapped[Product] = relationship(back_populates="inventory")


class Order(Base):
    """One customer checkout. It may contain items from several vendors; each OrderItem
    carries its own vendor and status so every vendor only manages their own part."""

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    customer_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    shipping_address: Mapped[str] = mapped_column(Text)
    total_amount: Mapped[Decimal] = mapped_column(Money)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    customer: Mapped[User] = relationship(back_populates="orders")
    items: Mapped[list["OrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")
    payment: Mapped["Payment"] = relationship(back_populates="order", uselist=False, cascade="all, delete-orphan")
    commissions: Mapped[list["Commission"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), index=True)
    product_name: Mapped[str] = mapped_column(String(200))  # snapshot, product may change later
    unit_price: Mapped[Decimal] = mapped_column(Money)  # snapshot of the price paid
    quantity: Mapped[int] = mapped_column(Integer)
    line_total: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[str] = mapped_column(String(20), default="placed")

    order: Mapped[Order] = relationship(back_populates="items")
    product: Mapped[Product] = relationship()
    vendor: Mapped[Vendor] = relationship()


class Payment(Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), unique=True)
    method: Mapped[str] = mapped_column(String(20))  # cod | mock_card
    status: Mapped[str] = mapped_column(String(20))  # pending | paid | partially_refunded | refunded
    amount: Mapped[Decimal] = mapped_column(Money)
    refunded_amount: Mapped[Decimal] = mapped_column(Money, default=Decimal("0.00"))
    reference: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    order: Mapped[Order] = relationship(back_populates="payment")


class Commission(Base):
    """Vendor-wise split of an order: how much the vendor earned and what the platform keeps."""

    __tablename__ = "commissions"
    __table_args__ = (UniqueConstraint("order_id", "vendor_id", name="uq_commission_order_vendor"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), index=True)
    gross_amount: Mapped[Decimal] = mapped_column(Money)
    commission_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))  # percent, frozen at order time
    commission_amount: Mapped[Decimal] = mapped_column(Money)
    vendor_payout: Mapped[Decimal] = mapped_column(Money)
    settlement_status: Mapped[str] = mapped_column(String(20), default="pending")  # pending|settled|void
    settled_at: Mapped[datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    order: Mapped[Order] = relationship(back_populates="commissions")
    vendor: Mapped[Vendor] = relationship()


# --------------------------------------------------------------------------------------
# Price comparison
# --------------------------------------------------------------------------------------
class Platform(Base):
    __tablename__ = "platforms"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    color: Mapped[str] = mapped_column(String(9), default="#444444")
    # typical delivery promise in minutes. In quick commerce the ETA is part of the real "price".
    delivery_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)


class CatalogItem(Base):
    """A product *as a shopper thinks of it* (e.g. 'Amul Milk 500ml'), independent of platform.
    Listings from each platform are matched onto one CatalogItem."""

    __tablename__ = "catalog_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    brand: Mapped[str] = mapped_column(String(80), default="")
    category: Mapped[str] = mapped_column(String(80), default="")
    size_label: Mapped[str] = mapped_column(String(40), default="")
    size_value: Mapped[float | None] = mapped_column(nullable=True)  # normalised: grams / ml / pieces
    size_unit: Mapped[str | None] = mapped_column(String(8), nullable=True)  # g | ml | pcs
    image_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    prices: Mapped[list["ProductPrice"]] = relationship(back_populates="item", cascade="all, delete-orphan")


class ProductPrice(Base):
    """Latest known price of one CatalogItem on one Platform."""

    __tablename__ = "product_prices"
    __table_args__ = (UniqueConstraint("catalog_item_id", "platform_id", name="uq_price_item_platform"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    catalog_item_id: Mapped[int] = mapped_column(ForeignKey("catalog_items.id"), index=True)
    platform_id: Mapped[int] = mapped_column(ForeignKey("platforms.id"), index=True)
    external_id: Mapped[str | None] = mapped_column(String(80), nullable=True)  # the platform's own SKU id
    listing_name: Mapped[str | None] = mapped_column(String(250), nullable=True)  # name as the platform shows it
    price: Mapped[Decimal] = mapped_column(Money)
    mrp: Mapped[Decimal | None] = mapped_column(Money, nullable=True)
    in_stock: Mapped[bool] = mapped_column(Boolean, default=True)
    source: Mapped[str] = mapped_column(String(40), default="seed")  # seed | collector
    fetched_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)

    item: Mapped[CatalogItem] = relationship(back_populates="prices")
    platform: Mapped[Platform] = relationship()
