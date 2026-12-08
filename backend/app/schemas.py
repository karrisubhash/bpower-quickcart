"""Pydantic request / response models. These validate every input and shape every output."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

# --------------------------------------------------------------------------------------
# Auth
# --------------------------------------------------------------------------------------


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)

    @field_validator("full_name")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()


class VendorRegisterIn(RegisterIn):
    shop_name: str = Field(min_length=2, max_length=150)
    description: str = Field(default="", max_length=1000)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    vendor_status: str | None = None
    shop_name: str | None = None


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# --------------------------------------------------------------------------------------
# Marketplace catalogue
# --------------------------------------------------------------------------------------


class CategoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)


class CategoryOut(BaseModel):
    id: int
    name: str
    slug: str


class ProductIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=4000)
    image_url: str | None = Field(default=None, max_length=500)
    price: float = Field(gt=0, le=10_000_000)
    category_id: int
    quantity: int = Field(ge=0, le=1_000_000)

    @field_validator("price")
    @classmethod
    def _two_decimals(cls, v: float) -> float:
        return round(v, 2)


class ProductUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    image_url: str | None = Field(default=None, max_length=500)
    price: float | None = Field(default=None, gt=0, le=10_000_000)
    category_id: int | None = None
    quantity: int | None = Field(default=None, ge=0, le=1_000_000)
    is_active: bool | None = None


class ProductOut(BaseModel):
    id: int
    name: str
    description: str
    image_url: str | None
    price: float
    category_id: int
    category_name: str
    vendor_id: int
    vendor_name: str
    stock: int
    in_stock: bool
    is_active: bool
    created_at: datetime


class ProductPage(BaseModel):
    items: list[ProductOut]
    total: int
    page: int
    page_size: int


# --------------------------------------------------------------------------------------
# Orders
# --------------------------------------------------------------------------------------


class CartLine(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=100)


class CheckoutIn(BaseModel):
    items: list[CartLine] = Field(min_length=1, max_length=50)
    shipping_address: str = Field(min_length=8, max_length=500)
    payment_method: Literal["cod", "mock_card"] = "cod"


class OrderItemOut(BaseModel):
    id: int
    product_id: int
    product_name: str
    vendor_id: int
    vendor_name: str
    unit_price: float
    quantity: int
    line_total: float
    status: str


class PaymentOut(BaseModel):
    method: str
    status: str
    amount: float
    refunded_amount: float
    reference: str


class OrderOut(BaseModel):
    id: int
    status: str
    total_amount: float
    shipping_address: str
    created_at: datetime
    customer_name: str | None = None
    items: list[OrderItemOut]
    payment: PaymentOut | None


class StatusUpdate(BaseModel):
    status: Literal["confirmed", "shipped", "delivered", "cancelled"]


class VendorOrderItemOut(OrderItemOut):
    order_id: int
    customer_name: str
    shipping_address: str
    created_at: datetime
    allowed_next: list[str]


class CommissionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    order_id: int
    vendor_id: int
    vendor_name: str
    gross_amount: float
    commission_rate: float
    commission_amount: float
    vendor_payout: float
    settlement_status: str
    settled_at: datetime | None


class EarningsOut(BaseModel):
    gross: float
    commission: float
    net_payout: float
    pending_payout: float
    settled_payout: float


# --------------------------------------------------------------------------------------
# Admin
# --------------------------------------------------------------------------------------


class VendorOut(BaseModel):
    id: int
    shop_name: str
    description: str
    status: str
    commission_rate: float
    owner_name: str
    owner_email: str
    product_count: int
    created_at: datetime


class CommissionRateIn(BaseModel):
    commission_rate: float = Field(ge=0, le=60)


class AdminStats(BaseModel):
    customers: int
    vendors_total: int
    vendors_pending: int
    products: int
    orders: int
    gross_sales: float
    platform_commission: float


class SettlementResult(BaseModel):
    settled_count: int
    total_vendor_payout: float
    total_commission: float


# --------------------------------------------------------------------------------------
# Price comparison
# --------------------------------------------------------------------------------------


class PlatformPriceOut(BaseModel):
    platform: str
    platform_slug: str
    color: str
    delivery_minutes: int | None = None
    price: float
    mrp: float | None
    discount_pct: float | None
    in_stock: bool
    last_updated: datetime
    is_lowest: bool
    listing_name: str | None = None


class CompareItemOut(BaseModel):
    id: int
    name: str
    brand: str
    category: str
    size_label: str
    image_url: str | None
    prices: list[PlatformPriceOut]
    lowest_price: float | None
    lowest_platform: str | None
    max_savings: float
    last_updated: datetime | None


class CompareResponse(BaseModel):
    items: list[CompareItemOut]
    total: int
    last_refreshed: datetime | None
