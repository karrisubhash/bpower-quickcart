"""Price-comparison API + the end-to-end collector refresh against the simulated platform APIs."""
import httpx
import pytest
from sqlalchemy import func, select

from app.config import settings
from app.models import CatalogItem, ProductPrice
from app.services import collector


def search(client, **params):
    r = client.get("/api/compare/search", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def item(data, name):
    return next(i for i in data["items"] if i["name"] == name)


def prices(it):
    return {p["platform_slug"]: p["price"] for p in it["prices"]}


# ---------------------------------------------------------------- the sample data from the brief
@pytest.mark.parametrize(
    "name, blinkit, zepto, cheapest",
    [
        ("Amul Milk 500ml", 34, 32, "Zepto"),
        ("Tata Salt 1kg", 28, 26, "Zepto"),
        ("Aashirvaad Atta 5kg", 265, 259, "Zepto"),
        ("Fortune Oil 1L", 145, 149, "Blinkit"),
    ],
)
def test_brief_sample_prices_and_lowest_highlight(client, name, blinkit, zepto, cheapest):
    it = item(search(client), name)
    got = prices(it)
    assert got["blinkit"] == blinkit and got["zepto"] == zepto
    assert it["lowest_platform"] == cheapest
    assert [p["platform"] for p in it["prices"] if p["is_lowest"]] == [cheapest]


def test_maggi_tie_highlights_every_cheapest_platform(client):
    maggi = item(search(client), "Maggi 70g")
    assert prices(maggi) == {"blinkit": 14, "zepto": 15, "instamart": 14}
    assert {p["platform_slug"] for p in maggi["prices"] if p["is_lowest"]} == {"blinkit", "instamart"}


def test_response_has_everything_the_brief_asks_for(client):
    data = search(client)
    assert data["total"] == 20 and data["last_refreshed"]
    milk = item(data, "Amul Milk 500ml")
    assert milk["image_url"] and milk["brand"] == "Amul"
    zepto = next(p for p in milk["prices"] if p["platform_slug"] == "zepto")
    assert zepto["mrp"] == 34 and zepto["discount_pct"] == 5.9  # (34-32)/34
    assert zepto["in_stock"] is True and zepto["delivery_minutes"] == 10
    assert zepto["last_updated"].endswith(("Z", "+00:00"))  # timezone-aware so browsers show local time correctly
    assert milk["max_savings"] == 2.0  # 34 vs 32


def test_out_of_stock_listing_is_never_the_lowest_price(client):
    eggs = item(search(client), "Farm Eggs 12pcs")
    zepto = next(p for p in eggs["prices"] if p["platform_slug"] == "zepto")
    assert zepto["price"] == 92 and zepto["in_stock"] is False and zepto["is_lowest"] is False  # cheapest, but unavailable
    assert eggs["lowest_price"] == 96 and eggs["lowest_platform"] == "Blinkit"
    assert eggs["prices"][-1]["platform_slug"] == "zepto"  # unavailable ones are listed last


def test_missing_platform_listing_is_simply_absent(client):
    assert set(prices(item(search(client), "Dettol Handwash 200ml"))) == {"blinkit", "zepto"}


# ---------------------------------------------------------------- search / filter / sort
def test_search_by_name_brand_and_category(client):
    assert [i["name"] for i in search(client, q="milk")["items"]] == ["Amul Milk 500ml"]
    assert {i["name"] for i in search(client, q="amul")["items"]} == {"Amul Milk 500ml", "Amul Butter 100g"}
    assert search(client, q="dairy")["total"] == 4
    assert search(client, q="zzzz-nothing")["items"] == []


def test_filter_by_platform_and_stock(client):
    data = search(client, platforms="blinkit,zepto")
    assert {p["platform_slug"] for i in data["items"] for p in i["prices"]} == {"blinkit", "zepto"}

    only_blinkit = item(search(client, platforms="blinkit"), "Fortune Oil 1L")
    assert [p["platform_slug"] for p in only_blinkit["prices"]] == ["blinkit"] and only_blinkit["lowest_platform"] == "Blinkit"

    stocked = search(client, in_stock_only="true")
    assert all(p["in_stock"] for i in stocked["items"] for p in i["prices"])
    assert "zepto" not in prices(item(stocked, "Farm Eggs 12pcs"))


def test_sort_and_price_range(client):
    asc = [i["lowest_price"] for i in search(client, sort="price_asc")["items"]]
    assert asc == sorted(asc) and asc[0] == 14
    desc = [i["lowest_price"] for i in search(client, sort="price_desc")["items"]]
    assert desc == sorted(desc, reverse=True) and desc[0] == 675  # India Gate rice on Zepto

    in_range = search(client, min_price=40, max_price=60)["items"]
    assert in_range and all(40 <= i["lowest_price"] <= 60 for i in in_range)

    by_savings = [i["max_savings"] for i in search(client, sort="savings")["items"]]
    assert by_savings == sorted(by_savings, reverse=True)
    names = [i["name"] for i in search(client, sort="name")["items"]]
    assert names == sorted(names, key=str.lower)

    assert client.get("/api/compare/search", params={"sort": "magic"}).status_code == 422
    assert client.get("/api/compare/search", params={"min_price": -1}).status_code == 422


def test_platforms_and_status_endpoints(client):
    assert [p["slug"] for p in client.get("/api/compare/platforms").json()] == ["blinkit", "zepto", "instamart"]
    status = client.get("/api/compare/status").json()
    assert {p["slug"]: p["listings"] for p in status["platforms"]} == {"blinkit": 20, "zepto": 20, "instamart": 19}


def test_refresh_endpoint_is_admin_only(client, customer):
    assert client.post("/api/compare/refresh").status_code == 401
    assert client.post("/api/compare/refresh", headers=customer).status_code == 403


# ---------------------------------------------------------------- collector end to end
def run_refresh(client, db, **kw):
    return collector.refresh_all(db, http_client=client, base_url="http://testserver/mock", sleep=lambda s: None, **kw)


def test_refresh_pulls_all_three_differently_shaped_apis_and_matches_every_listing(client, db):
    summary = run_refresh(client, db)
    assert summary["blinkit"] == {"fetched": 20, "matched": 20, "created": 0, "duplicates": 0}
    assert summary["zepto"] == {"fetched": 20, "matched": 20, "created": 0, "duplicates": 0}  # paise -> rupees handled
    assert summary["instamart"] == {"fetched": 19, "matched": 19, "created": 0, "duplicates": 0}

    assert db.scalar(select(func.count()).select_from(CatalogItem)) == 20  # no duplicate products invented
    rows = db.scalars(select(ProductPrice)).all()
    assert len(rows) == 59 and all(r.source == "collector" for r in rows)

    after = item(search(client), "Amul Milk 500ml")
    assert prices(after) == {"blinkit": 34, "zepto": 32, "instamart": 33}  # same numbers: paise were converted
    assert collector.last_run()["platforms"]["zepto"]["fetched"] == 20


def test_refresh_picks_up_price_changes(client, db, monkeypatch):
    monkeypatch.setattr(settings, "mock_price_jitter", True)
    run_refresh(client, db)
    seed = {"Amul Milk 500ml": {"blinkit": 34, "zepto": 32, "instamart": 33}}
    got = prices(item(search(client), "Amul Milk 500ml"))
    assert all(abs(got[k] - v) <= 1 for k, v in seed["Amul Milk 500ml"].items())  # drifted by at most a rupee
    assert all(p["price"] <= (p["mrp"] or p["price"]) for i in search(client)["items"] for p in i["prices"])  # never above MRP


def test_one_platform_failing_does_not_stop_the_others(client, db):
    def handler(request: httpx.Request) -> httpx.Response:
        if "/blinkit/" in request.url.path:
            return httpx.Response(500, text="boom")
        real = client.get(str(request.url))
        return httpx.Response(real.status_code, json=real.json())

    flaky = httpx.Client(transport=httpx.MockTransport(handler))
    summary = collector.refresh_all(db, http_client=flaky, base_url="http://testserver/mock", sleep=lambda s: None)
    assert "error" in summary["blinkit"] and "failed after" in summary["blinkit"]["error"]
    assert summary["zepto"]["fetched"] == 20 and summary["instamart"]["fetched"] == 19


def test_simulated_platform_rate_limit_returns_429(client):
    from app.routers import mock_platforms

    statuses = [client.get("/mock/zepto/search", params={"q": "dairy"}).status_code for _ in range(mock_platforms.RATE_LIMIT_REQUESTS + 1)]
    assert statuses[:-1] == [200] * mock_platforms.RATE_LIMIT_REQUESTS and statuses[-1] == 429
    assert client.get("/mock/blinkit/search").status_code == 200  # limit is per platform
