"""Price-collection pipeline: fetch -> parse -> match -> upsert.

    PlatformAdapter  knows ONE platform's URL + JSON shape and turns it into RawListing objects
    ResilientClient  HTTP with timeouts, retries, exponential backoff, Retry-After and a polite delay
    collect()        walks every page of every search query (pagination) for one adapter
    ingest()         matches listings onto CatalogItems (services/matching.py) and upserts prices
    refresh_all()    runs the whole thing for every platform; one platform failing doesn't stop the rest

Only sources we are allowed to use are queried (a partner API, an official feed or -- as in this
demo -- the simulated platform APIs). To add a real source you write one new adapter; nothing else changes.
"""
import logging
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..mock_data import CATEGORY_QUERIES
from ..models import CatalogItem, Platform, ProductPrice
from . import matching

log = logging.getLogger("collector")


class CollectorError(RuntimeError):
    pass


@dataclass
class RawListing:
    """Platform-independent shape every adapter produces."""

    platform_slug: str
    external_id: str
    name: str
    size_text: str
    price: Decimal
    mrp: Decimal | None
    in_stock: bool


def _dec(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


# --------------------------------------------------------------------------------------
# Adapters: one per platform, each parses that platform's own JSON shape
# --------------------------------------------------------------------------------------
class PlatformAdapter(ABC):
    slug: str

    def request(self, query: str, page: int, limit: int) -> tuple[str, dict]:
        return f"/{self.slug}/search", {"q": query, "page": page, "limit": limit}

    @abstractmethod
    def parse(self, payload: dict) -> tuple[list[RawListing], int | None]:
        """Return (listings, next_page or None)."""


class BlinkitAdapter(PlatformAdapter):
    slug = "blinkit"

    def parse(self, payload):
        rows = [
            RawListing(self.slug, str(r["id"]), r["name"], r.get("unit", ""), _dec(r["price"]),
                       _dec(r["mrp"]) if r.get("mrp") else None, int(r.get("inventory", 0)) > 0)
            for r in payload.get("products", [])
        ]
        return rows, payload.get("next_page")


class ZeptoAdapter(PlatformAdapter):
    slug = "zepto"

    def parse(self, payload):
        rows = [
            # Zepto reports money in paise -> convert to rupees
            RawListing(self.slug, str(r["productId"]), r["title"], r.get("packSize", ""),
                       _dec(Decimal(r["sellingPrice"]) / 100),
                       _dec(Decimal(r["mrp"]) / 100) if r.get("mrp") else None, not r.get("outOfStock", False))
            for r in payload.get("data", {}).get("items", [])
        ]
        pagination = payload.get("pagination", {})
        return rows, (pagination["page"] + 1 if pagination.get("hasMore") else None)


class InstamartAdapter(PlatformAdapter):
    slug = "instamart"

    def parse(self, payload):
        rows = [
            RawListing(self.slug, str(r["sku"]), r["display_name"], r.get("quantity", ""), _dec(r["offer_price"]),
                       _dec(r["list_price"]) if r.get("list_price") else None, bool(r.get("in_stock", True)))
            for r in payload.get("results", [])
        ]
        meta = payload.get("meta", {})
        return rows, (meta["page"] + 1 if meta.get("page", 1) < meta.get("total_pages", 1) else None)


ADAPTERS: list[PlatformAdapter] = [BlinkitAdapter(), ZeptoAdapter(), InstamartAdapter()]


# --------------------------------------------------------------------------------------
# HTTP client with the manners a scraper/collector needs
# --------------------------------------------------------------------------------------
class ResilientClient:
    RETRY_STATUS = {429, 500, 502, 503, 504}

    def __init__(
        self,
        client: httpx.Client,
        base_url: str,
        min_interval: float = 0.0,
        max_retries: int = 4,
        backoff_base: float = 0.5,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.client = client
        self.base_url = base_url.rstrip("/")
        self.min_interval = min_interval  # politeness delay between our own requests
        self.max_retries = max_retries
        self.backoff_base = backoff_base
        self._sleep = sleep
        self._last_call = 0.0

    def get_json(self, path: str, params: dict) -> dict:
        url = f"{self.base_url}{path}"
        last_error = "unknown error"
        for attempt in range(self.max_retries + 1):
            wait = self.min_interval - (time.monotonic() - self._last_call)
            if wait > 0:
                self._sleep(wait)
            self._last_call = time.monotonic()
            try:
                resp = self.client.get(url, params=params, timeout=10.0)
            except httpx.TransportError as exc:  # timeouts, connection resets, DNS ...
                last_error = f"{type(exc).__name__}: {exc}"
            else:
                if resp.status_code == 200:
                    try:
                        return resp.json()
                    except ValueError as exc:
                        raise CollectorError(f"{url} returned invalid JSON") from exc
                if resp.status_code not in self.RETRY_STATUS:
                    raise CollectorError(f"{url} -> HTTP {resp.status_code}")  # 404/403 etc: retrying won't help
                last_error = f"HTTP {resp.status_code}"
                retry_after = resp.headers.get("Retry-After")
                if resp.status_code == 429 and retry_after and retry_after.isdigit():
                    self._sleep(min(int(retry_after), 30))  # the server told us exactly how long to back off
                    continue
            if attempt < self.max_retries:
                self._sleep(self.backoff_base * (2**attempt))  # 0.5s, 1s, 2s, 4s ...
        raise CollectorError(f"{url} failed after {self.max_retries + 1} attempts ({last_error})")


# --------------------------------------------------------------------------------------
# Collect (pagination) and ingest (matching + upsert)
# --------------------------------------------------------------------------------------
def collect(adapter: PlatformAdapter, http: ResilientClient, queries: list[str], limit: int = 8, max_pages: int = 25) -> list[RawListing]:
    seen: dict[str, RawListing] = {}
    for query in queries:
        page: int | None = 1
        pages = 0
        while page is not None and pages < max_pages:  # max_pages guards against a buggy "next" loop
            path, params = adapter.request(query, page, limit)
            listings, page = adapter.parse(http.get_json(path, params))
            pages += 1
            for item in listings:
                seen.setdefault(item.external_id, item)  # same SKU can show up in several searches
    return list(seen.values())


def ingest(db: Session, platform: Platform, listings: list[RawListing], source: str = "collector") -> dict:
    """Match listings to catalogue items and upsert the latest price. Returns counts."""
    now = datetime.now(timezone.utc)
    catalogue = list(db.scalars(select(CatalogItem)).all())
    existing = {
        p.catalog_item_id: p for p in db.scalars(select(ProductPrice).where(ProductPrice.platform_id == platform.id))
    }
    touched: set[int] = set()
    stats = {"fetched": len(listings), "matched": 0, "created": 0, "duplicates": 0}

    for lst in listings:
        size = matching.parse_size(lst.size_text) or matching.parse_size(lst.name)
        item, _score = matching.best_match(lst.name, size, catalogue)
        if item is None:  # nothing similar yet -> grow the catalogue
            tokens = matching.tokens(lst.name)
            item = CatalogItem(
                name=f"{lst.name} {matching.size_label(size)}".strip(),
                brand=tokens[0].title() if tokens else "",
                size_label=matching.size_label(size),
                size_value=size.value if size else None,
                size_unit=size.unit if size else None,
            )
            db.add(item)
            db.flush()
            catalogue.append(item)
            stats["created"] += 1
        else:
            stats["matched"] += 1

        if item.id in touched:  # two listings on one platform map to one item: keep the first
            stats["duplicates"] += 1
            continue
        touched.add(item.id)

        row = existing.get(item.id)
        if row is None:
            row = ProductPrice(catalog_item_id=item.id, platform_id=platform.id, price=lst.price)
            db.add(row)
            existing[item.id] = row
        row.external_id = lst.external_id
        row.listing_name = lst.name
        row.price, row.mrp, row.in_stock = lst.price, lst.mrp, lst.in_stock
        row.source, row.fetched_at = source, now
    db.commit()
    return stats


# --------------------------------------------------------------------------------------
# Orchestration + scheduling
# --------------------------------------------------------------------------------------
_last_run: dict = {}


def last_run() -> dict:
    return dict(_last_run)


def refresh_all(
    db: Session,
    http_client: httpx.Client | None = None,
    base_url: str | None = None,
    queries: list[str] | None = None,
    min_interval: float | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> dict:
    """Refresh every platform. `http_client` can be injected (tests pass a TestClient)."""
    owns_client = http_client is None
    client = http_client or httpx.Client(follow_redirects=False)
    base = base_url or settings.mock_platform_base_url
    interval = settings.collector_min_interval if min_interval is None else min_interval
    queries = queries or CATEGORY_QUERIES
    summary: dict = {}
    started = datetime.now(timezone.utc)
    try:
        platforms = {p.slug: p for p in db.scalars(select(Platform))}
        for adapter in ADAPTERS:
            platform = platforms.get(adapter.slug)
            if platform is None:
                summary[adapter.slug] = {"error": "platform not configured"}
                continue
            try:
                http = ResilientClient(client, base, min_interval=interval, sleep=sleep)
                listings = collect(adapter, http, queries)
                summary[adapter.slug] = ingest(db, platform, listings)
            except Exception as exc:  # isolate failures: Blinkit down must not block Zepto
                db.rollback()
                log.warning("refresh failed for %s: %s", adapter.slug, exc)
                summary[adapter.slug] = {"error": str(exc)}
    finally:
        if owns_client:
            client.close()
    _last_run.clear()
    _last_run.update({"started_at": started, "finished_at": datetime.now(timezone.utc), "platforms": summary})
    return summary


def start_scheduler(session_factory, interval_minutes: int) -> threading.Event:
    """Background refresh every N minutes. Returns an Event; set() it to stop the thread."""
    stop = threading.Event()

    def loop():
        while not stop.wait(interval_minutes * 60):
            try:
                with session_factory() as db:
                    refresh_all(db)
            except Exception:
                log.exception("scheduled refresh crashed")

    threading.Thread(target=loop, name="price-refresh", daemon=True).start()
    return stop
