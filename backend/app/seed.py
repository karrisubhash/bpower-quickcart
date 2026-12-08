"""Demo data so the app is usable the first time it starts (only runs on an empty database)."""
import re
from urllib.parse import quote

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .mock_data import MOCK_PRODUCTS, PLATFORMS
from .models import CatalogItem, Category, Inventory, Platform, Product, ProductPrice, User, Vendor, utcnow
from .security import hash_password
from .services import matching

DEMO_PASSWORDS = {
    "vendor1@quickcart.dev": "Vendor@123",
    "vendor2@quickcart.dev": "Vendor@123",
    "vendor3@quickcart.dev": "Vendor@123",
    "customer@quickcart.dev": "Customer@123",
}


def placeholder(emoji: str, hue: int) -> str:
    """URL of the generated SVG picture (see main.py) so the demo needs no image hosting."""
    return f"/api/placeholder.svg?emoji={quote(emoji)}&hue={hue}"


def _hue(text: str) -> int:
    return sum(ord(c) for c in text) * 7 % 360


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


# --------------------------------------------------------------------------------------
# Price comparison
# --------------------------------------------------------------------------------------
def seed_compare(db: Session) -> None:
    if db.scalar(select(func.count()).select_from(Platform)):
        return
    platforms = {}
    for spec in PLATFORMS:
        platforms[spec["slug"]] = Platform(**spec)
        db.add(platforms[spec["slug"]])
    db.flush()

    now = utcnow()
    for mp in MOCK_PRODUCTS:
        size = matching.parse_size(mp.size)
        item = CatalogItem(
            name=mp.display_name,
            brand=mp.brand,
            category=mp.category,
            size_label=mp.size,
            size_value=size.value if size else None,
            size_unit=size.unit if size else None,
            image_url=placeholder(mp.emoji, _hue(mp.category)),
        )
        db.add(item)
        db.flush()
        for slug, price in mp.prices.items():
            if price is None:
                continue
            db.add(
                ProductPrice(
                    catalog_item_id=item.id,
                    platform_id=platforms[slug].id,
                    external_id=f"seed-{mp.sku}",
                    listing_name=mp.aliases.get(slug, mp.name),
                    price=price,
                    mrp=mp.mrp,
                    in_stock=slug not in mp.out_of_stock,
                    source="seed",
                    fetched_at=now,
                )
            )
    db.commit()


# --------------------------------------------------------------------------------------
# Marketplace
# --------------------------------------------------------------------------------------
CATEGORIES = ["Electronics", "Home & Kitchen", "Fashion", "Books & Stationery", "Sports & Fitness"]

# (vendor email, shop, commission %, status, [(name, description, price, stock, category, emoji)])
VENDORS = [
    (
        "vendor1@quickcart.dev", "TechNest Electronics", "Everyday gadgets with a 1-year warranty.", 10, "approved",
        [
            ("Wireless Earbuds Pro", "Bluetooth 5.3, 30h battery with charging case, IPX5 sweat resistant.", 1999, 40, "Electronics", "🎧"),
            ("10000mAh Power Bank", "Slim 22.5W fast-charging power bank with dual output.", 1299, 60, "Electronics", "🔋"),
            ("Smart Fitness Band", "1.47\" AMOLED, heart-rate + SpO2, 14-day battery.", 2499, 25, "Sports & Fitness", "⌚"),
            ("USB-C Fast Charger 33W", "GaN charger, folding pins, works with phones and tablets.", 699, 100, "Electronics", "🔌"),
        ],
    ),
    (
        "vendor2@quickcart.dev", "HomeHaven Living", "Kitchen and home essentials, carefully picked.", 12, "approved",
        [
            ("Stainless Steel Water Bottle 750ml", "Double-wall vacuum insulated, keeps drinks cold for 24h.", 449, 80, "Home & Kitchen", "🍶"),
            ("Non-Stick Cookware Set (3 pc)", "Induction-friendly kadhai, tawa and frying pan with cool-touch handles.", 1899, 30, "Home & Kitchen", "🍳"),
            ("Cotton Bedsheet Set (Double)", "144 TC cotton, 1 double bedsheet + 2 pillow covers, colour-fast.", 999, 45, "Home & Kitchen", "🛏️"),
            ("Bamboo Desk Organizer", "Five-compartment organizer for pens, notes and a phone stand.", 549, 50, "Books & Stationery", "🗂️"),
        ],
    ),
    ("vendor3@quickcart.dev", "PageTurner Books", "Used and new books. (Awaiting admin approval in the demo.)", 10, "pending", []),
]


def seed_marketplace(db: Session) -> None:
    if db.scalar(select(func.count()).select_from(User)):
        return

    db.add(User(email=settings.admin_email.lower(), full_name="Platform Admin",
                password_hash=hash_password(settings.admin_password), role="admin"))
    db.add(User(email="customer@quickcart.dev", full_name="Demo Customer",
                password_hash=hash_password(DEMO_PASSWORDS["customer@quickcart.dev"]), role="customer"))

    categories = {}
    for name in CATEGORIES:
        categories[name] = Category(name=name, slug=_slug(name))
        db.add(categories[name])
    db.flush()

    for email, shop, description, rate, vstatus, products in VENDORS:
        user = User(email=email, full_name=shop + " Owner", password_hash=hash_password(DEMO_PASSWORDS[email]), role="vendor")
        vendor = Vendor(shop_name=shop, description=description, status=vstatus, commission_rate=rate)
        user.vendor = vendor
        db.add(user)
        db.flush()
        for name, desc, price, stock, cat, emoji in products:
            p = Product(
                vendor_id=vendor.id,
                category_id=categories[cat].id,
                name=name,
                description=desc,
                price=price,
                image_url=placeholder(emoji, _hue(cat)),
            )
            p.inventory = Inventory(quantity=stock)
            db.add(p)
    db.commit()


def seed_all(db: Session) -> None:
    seed_marketplace(db)
    seed_compare(db)
