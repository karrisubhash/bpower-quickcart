"""Demo data for the price-comparison side.

This is the "ground truth" behind the *simulated* Blinkit / Zepto / Instamart APIs
(see routers/mock_platforms.py) and also the initial database seed.

The first five rows are the sample data from the assignment brief:
    Amul Milk 500ml    Blinkit 34   Zepto 32
    Tata Salt 1kg      Blinkit 28   Zepto 26
    Aashirvaad Atta 5kg Blinkit 265 Zepto 259
    Fortune Oil 1L     Blinkit 145  Zepto 149
    Maggi 70g          Blinkit 14   Zepto 15
"""
from dataclasses import dataclass, field

PLATFORMS = [
    {"slug": "blinkit", "name": "Blinkit", "color": "#e0a800", "delivery_minutes": 10},
    {"slug": "zepto", "name": "Zepto", "color": "#7b2cbf", "delivery_minutes": 10},
    {"slug": "instamart", "name": "Instamart", "color": "#fc8019", "delivery_minutes": 15},
]


@dataclass(frozen=True)
class MockProduct:
    sku: str
    name: str  # without the pack size
    brand: str
    size: str  # compact, e.g. "500ml"
    category: str
    emoji: str
    mrp: float
    prices: dict[str, float | None]  # platform slug -> price (None = not listed there)
    out_of_stock: frozenset[str] = field(default_factory=frozenset)
    # How a platform words the product title when it differs from `name`
    aliases: dict[str, str] = field(default_factory=dict)

    @property
    def display_name(self) -> str:
        return f"{self.name} {self.size}"


def _p(sku, name, brand, size, category, emoji, mrp, blinkit, zepto, instamart, oos=(), aliases=None):
    return MockProduct(
        sku=sku,
        name=name,
        brand=brand,
        size=size,
        category=category,
        emoji=emoji,
        mrp=mrp,
        prices={"blinkit": blinkit, "zepto": zepto, "instamart": instamart},
        out_of_stock=frozenset(oos),
        aliases=aliases or {},
    )


MOCK_PRODUCTS: list[MockProduct] = [
    # --- the five from the brief ---
    _p("amul-milk", "Amul Milk", "Amul", "500ml", "Dairy", "🥛", 34, 34, 32, 33),
    _p("tata-salt", "Tata Salt", "Tata", "1kg", "Staples", "🧂", 30, 28, 26, 27),
    _p("aashirvaad-atta", "Aashirvaad Atta", "Aashirvaad", "5kg", "Staples", "🌾", 290, 265, 259, 262, oos=("instamart",)),
    _p("fortune-oil", "Fortune Oil", "Fortune", "1L", "Staples", "🫒", 165, 145, 149, 147),
    _p("maggi", "Maggi", "Maggi", "70g", "Snacks", "🍜", 15, 14, 15, 14,
       aliases={"blinkit": "Maggi 2-minute Masala Noodles", "instamart": "Maggi Masala Noodles"}),
    # --- extra catalogue ---
    _p("amul-butter", "Amul Butter", "Amul", "100g", "Dairy", "🧈", 62, 58, 57, 59),
    _p("britannia-bread", "Britannia Bread", "Britannia", "400g", "Bakery", "🍞", 50, 45, 47, 46),
    _p("tata-tea", "Tata Tea Gold", "Tata", "500g", "Beverages", "🍵", 310, 285, 279, 290),
    _p("india-gate-rice", "India Gate Basmati Rice", "India Gate", "5kg", "Staples", "🍚", 780, 690, 675, 699,
       oos=("blinkit",)),
    _p("madhur-sugar", "Madhur Sugar", "Madhur", "1kg", "Staples", "🍬", 58, 52, 50, 51),
    _p("farm-eggs", "Farm Eggs", "Farm", "12pcs", "Dairy", "🥚", 110, 96, 92, 99, oos=("zepto",)),
    _p("mother-dairy-curd", "Mother Dairy Curd", "Mother Dairy", "400g", "Dairy", "🥣", 45, 40, 38, 40),
    _p("coca-cola", "Coca-Cola", "Coca-Cola", "750ml", "Beverages", "🥤", 45, 40, 38, 40,
       aliases={"zepto": "Coca Cola Soft Drink"}),
    _p("lays-classic", "Lays Classic Salted", "Lays", "52g", "Snacks", "🥔", 20, 20, 20, 19,
       aliases={"instamart": "Lay's Classic Salted Chips"}),
    _p("dettol-handwash", "Dettol Handwash", "Dettol", "200ml", "Household", "🧼", 110, 99, 95, None),
    _p("surf-excel", "Surf Excel Easy Wash", "Surf", "1kg", "Household", "🧺", 140, 130, 126, 128,
       aliases={"blinkit": "Surf Excel Easy Wash Detergent Powder"}),
    _p("colgate-maxfresh", "Colgate MaxFresh", "Colgate", "150g", "Personal Care", "🪥", 120, 105, 99, 102,
       aliases={"zepto": "Colgate MaxFresh Toothpaste"}),
    _p("onion", "Onion", "Onion", "1kg", "Produce", "🧅", 45, 38, 35, 40, oos=("blinkit",)),
    _p("real-juice", "Real Mixed Fruit Juice", "Real", "1L", "Beverages", "🧃", 120, 110, 105, 112,
       aliases={"zepto": "Real Fruit Power Mixed Fruit Juice"}),
    _p("parle-g", "Parle-G Biscuits", "Parle-G", "800g", "Snacks", "🍪", 90, 80, 78, 82),
]

CATEGORY_QUERIES = sorted({p.category for p in MOCK_PRODUCTS})
