"""Simulated quick-commerce platform APIs.

WHY THIS EXISTS
Blinkit and Zepto sit behind Cloudflare/bot protection and their terms forbid scraping, so this project
does not scrape them. Instead the app serves three fake platform APIs under /mock/<platform>/search
that behave like the real thing a data partner or an official API would give you:

  * each platform has its OWN JSON shape and field names (so the adapters have real parsing to do)
  * results are paginated
  * prices drift a little over time (optional jitter) so refreshes visibly change data
  * a sliding-window rate limit answers HTTP 429 + Retry-After when a client is too aggressive

The collectors in services/collector.py talk to these endpoints over plain HTTP, exactly the way they
would talk to a permitted real source -- only the base URL and the adapter would change.
"""
import hashlib
import re
import time
from collections import defaultdict, deque

from fastapi import APIRouter, HTTPException, Query, Response

from ..config import settings
from ..mock_data import MOCK_PRODUCTS, MockProduct

router = APIRouter(prefix="/mock", tags=["mock-platforms"])

RATE_LIMIT_REQUESTS = 60  # per platform ...
RATE_LIMIT_WINDOW = 10.0  # ... per this many seconds
_hits: dict[str, deque] = defaultdict(deque)


def _check_rate_limit(platform: str, response: Response) -> None:
    now = time.monotonic()
    window = _hits[platform]
    while window and now - window[0] > RATE_LIMIT_WINDOW:
        window.popleft()
    if len(window) >= RATE_LIMIT_REQUESTS:
        raise HTTPException(429, "Too many requests", headers={"Retry-After": "2"})
    window.append(now)


def reset_rate_limits() -> None:  # used by tests
    _hits.clear()


def _jitter(sku: str, platform: str) -> int:
    """-1, 0 or +1 rupee, stable within a 10-minute bucket so repeated calls agree."""
    if not settings.mock_price_jitter:
        return 0
    bucket = int(time.time() // 600)
    digest = hashlib.md5(f"{sku}:{platform}:{bucket}".encode()).hexdigest()
    return int(digest, 16) % 3 - 1


def _current(p: MockProduct, platform: str):
    """(price, mrp, in_stock, title, size_spaced) for a product on a platform, or None if not listed."""
    base = p.prices.get(platform)
    if base is None:
        return None
    price = min(max(base + _jitter(p.sku, platform), 1), p.mrp)
    title = p.aliases.get(platform, p.name)
    spaced = re.sub(r"(\d)([A-Za-z])", r"\1 \2", p.size)  # "500ml" -> "500 ml"
    return price, p.mrp, platform not in p.out_of_stock, title, spaced


def _select(platform: str, q: str):
    needle = q.strip().lower()
    rows = []
    for p in MOCK_PRODUCTS:
        cur = _current(p, platform)
        if cur is None:
            continue
        haystack = f"{p.name} {p.brand} {p.category}".lower()
        if needle and needle not in haystack:
            continue
        rows.append((p, cur))
    return rows


def _page(rows, page: int, limit: int):
    total_pages = max(1, -(-len(rows) // limit))
    start = (page - 1) * limit
    return rows[start : start + limit], total_pages


# ---- Platform A: "Blinkit"-style -- flat list, `next_page` cursor, whole-rupee numbers -----------
@router.get("/blinkit/search")
def blinkit_search(response: Response, q: str = "", page: int = Query(1, ge=1), limit: int = Query(8, ge=1, le=20)):
    _check_rate_limit("blinkit", response)
    rows, total_pages = _page(_select("blinkit", q), page, limit)
    return {
        "products": [
            {
                "id": f"BLK-{p.sku}",
                "name": title,
                "unit": spaced,
                "price": price,
                "mrp": mrp,
                "inventory": 25 if in_stock else 0,
                "image": None,
            }
            for p, (price, mrp, in_stock, title, spaced) in rows
        ],
        "next_page": page + 1 if page < total_pages else None,
    }


# ---- Platform B: "Zepto"-style -- nested under data.items, prices in PAISE, pagination.hasMore -----
@router.get("/zepto/search")
def zepto_search(response: Response, q: str = "", page: int = Query(1, ge=1), limit: int = Query(8, ge=1, le=20)):
    _check_rate_limit("zepto", response)
    rows, total_pages = _page(_select("zepto", q), page, limit)
    return {
        "data": {
            "items": [
                {
                    "productId": f"ZPT-{p.sku}",
                    "title": f"{title} ({spaced})",
                    "packSize": spaced,
                    "sellingPrice": int(price * 100),
                    "mrp": int(mrp * 100),
                    "outOfStock": not in_stock,
                    "imageUrl": None,
                }
                for p, (price, mrp, in_stock, title, spaced) in rows
            ]
        },
        "pagination": {"page": page, "hasMore": page < total_pages},
    }


# ---- Platform C: "Instamart"-style -- `results` list, string quantity, float prices, page counts ---
@router.get("/instamart/search")
def instamart_search(response: Response, q: str = "", page: int = Query(1, ge=1), limit: int = Query(8, ge=1, le=20)):
    _check_rate_limit("instamart", response)
    rows, total_pages = _page(_select("instamart", q), page, limit)
    return {
        "results": [
            {
                "sku": f"IM-{p.sku}",
                "display_name": title,
                "quantity": spaced,
                "offer_price": float(price),
                "list_price": float(mrp),
                "in_stock": in_stock,
            }
            for p, (price, mrp, in_stock, title, spaced) in rows
        ],
        "meta": {"page": page, "total_pages": total_pages},
    }
