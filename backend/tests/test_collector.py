"""Unit tests for the collector building blocks, using fake HTTP transports (no network, no sleeping)."""
from decimal import Decimal

import httpx
import pytest

from app.services.collector import (
    BlinkitAdapter,
    CollectorError,
    InstamartAdapter,
    ResilientClient,
    ZeptoAdapter,
    collect,
)


def make_client(responses, sleeps=None, **kw):
    """ResilientClient whose server replays `responses` (Response objects or exceptions) in order."""
    calls = []

    def handler(request):
        calls.append(request)
        nxt = responses[min(len(calls) - 1, len(responses) - 1)]
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    http = httpx.Client(transport=httpx.MockTransport(handler))
    sleeps = sleeps if sleeps is not None else []
    return ResilientClient(http, "http://platform.test", sleep=sleeps.append, **kw), calls, sleeps


# ---------------------------------------------------------------- retries / backoff
def test_success_first_time():
    client, calls, sleeps = make_client([httpx.Response(200, json={"ok": 1})])
    assert client.get_json("/x", {}) == {"ok": 1}
    assert len(calls) == 1 and sleeps == []


def test_429_honours_retry_after_header():
    client, calls, sleeps = make_client([httpx.Response(429, headers={"Retry-After": "2"}), httpx.Response(200, json={"ok": 1})])
    assert client.get_json("/x", {}) == {"ok": 1}
    assert len(calls) == 2 and sleeps == [2]  # waited exactly what the server asked


def test_5xx_uses_exponential_backoff_then_recovers():
    client, calls, sleeps = make_client([httpx.Response(500), httpx.Response(503), httpx.Response(200, json={"ok": 1})], backoff_base=0.5)
    assert client.get_json("/x", {}) == {"ok": 1}
    assert len(calls) == 3 and sleeps == [0.5, 1.0]


def test_gives_up_after_max_retries():
    client, calls, _ = make_client([httpx.Response(503)], max_retries=3)
    with pytest.raises(CollectorError, match="failed after 4 attempts"):
        client.get_json("/x", {})
    assert len(calls) == 4


def test_network_errors_are_retried():
    client, calls, _ = make_client([httpx.ConnectError("refused"), httpx.ReadTimeout("slow"), httpx.Response(200, json={"ok": 1})])
    assert client.get_json("/x", {}) == {"ok": 1} and len(calls) == 3


def test_client_errors_are_not_retried():
    client, calls, _ = make_client([httpx.Response(404)])
    with pytest.raises(CollectorError, match="HTTP 404"):
        client.get_json("/x", {})
    assert len(calls) == 1  # retrying a 404/403 would only hammer the server


def test_invalid_json_is_an_error():
    client, _, _ = make_client([httpx.Response(200, text="<html>captcha</html>")])
    with pytest.raises(CollectorError, match="invalid JSON"):
        client.get_json("/x", {})


# ---------------------------------------------------------------- adapters parse their own shapes
def test_blinkit_adapter():
    rows, nxt = BlinkitAdapter().parse(
        {"products": [{"id": "B1", "name": "Amul Milk", "unit": "500 ml", "price": 34, "mrp": 34, "inventory": 0}], "next_page": 2}
    )
    assert nxt == 2 and rows[0].price == Decimal("34.00") and rows[0].in_stock is False  # inventory 0 -> out of stock


def test_zepto_adapter_converts_paise_and_reads_has_more():
    adapter = ZeptoAdapter()
    rows, nxt = adapter.parse(
        {"data": {"items": [{"productId": "Z1", "title": "Amul Milk (500 ml)", "packSize": "500 ml", "sellingPrice": 3200, "mrp": 3400, "outOfStock": False}]},
         "pagination": {"page": 1, "hasMore": True}}
    )
    assert rows[0].price == Decimal("32.00") and rows[0].mrp == Decimal("34.00") and nxt == 2
    assert adapter.parse({"data": {"items": []}, "pagination": {"page": 3, "hasMore": False}}) == ([], None)


def test_instamart_adapter_uses_total_pages():
    adapter = InstamartAdapter()
    row = {"sku": "I1", "display_name": "Amul Milk", "quantity": "500 ml", "offer_price": 33.0, "list_price": 34.0, "in_stock": True}
    assert adapter.parse({"results": [row], "meta": {"page": 1, "total_pages": 3}})[1] == 2
    assert adapter.parse({"results": [row], "meta": {"page": 3, "total_pages": 3}})[1] is None


# ---------------------------------------------------------------- pagination
def blinkit_page(page, ids, next_page):
    return httpx.Response(
        200,
        json={"products": [{"id": i, "name": f"Item {i}", "unit": "1 kg", "price": 10, "mrp": 12, "inventory": 5} for i in ids], "next_page": next_page},
    )


def test_collect_walks_every_page_and_dedupes_across_queries():
    client, calls, _ = make_client([blinkit_page(1, ["a", "b"], 2), blinkit_page(2, ["c"], None), blinkit_page(1, ["c", "d"], None)])
    listings = collect(BlinkitAdapter(), client, ["dairy", "snacks"], limit=2)
    assert [l.external_id for l in listings] == ["a", "b", "c", "d"]  # "c" returned by both searches, kept once
    assert [(c.url.params["q"], c.url.params["page"]) for c in calls] == [("dairy", "1"), ("dairy", "2"), ("snacks", "1")]


def test_collect_stops_if_the_next_page_cursor_never_ends():
    client, calls, _ = make_client([blinkit_page(1, ["a"], 2)])  # server claims there is always another page
    collect(BlinkitAdapter(), client, [""], max_pages=5)
    assert len(calls) == 5
