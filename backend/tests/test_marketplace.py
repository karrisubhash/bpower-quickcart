"""Marketplace: browsing, vendor CRUD, checkout with vendor-wise splitting, commissions, settlement."""
from conftest import product_id


# ---------------------------------------------------------------- browsing
def test_product_listing_search_filter_sort_and_pagination(client):
    page = client.get("/api/products", params={"page_size": 5}).json()
    assert page["total"] == 8 and len(page["items"]) == 5 and page["page"] == 1
    second = client.get("/api/products", params={"page_size": 5, "page": 2}).json()
    assert len(second["items"]) == 3
    assert not {p["id"] for p in page["items"]} & {p["id"] for p in second["items"]}

    assert [p["name"] for p in client.get("/api/products", params={"q": "charger"}).json()["items"]] == ["USB-C Fast Charger 33W"]

    cats = {c["name"]: c["id"] for c in client.get("/api/categories").json()}
    elec = client.get("/api/products", params={"category_id": cats["Electronics"]}).json()
    assert elec["total"] == 3 and all(p["category_name"] == "Electronics" for p in elec["items"])

    cheap_first = [p["price"] for p in client.get("/api/products", params={"sort": "price_asc", "page_size": 50}).json()["items"]]
    assert cheap_first == sorted(cheap_first)
    in_range = client.get("/api/products", params={"min_price": 500, "max_price": 1000, "page_size": 50}).json()["items"]
    assert in_range and all(500 <= p["price"] <= 1000 for p in in_range)

    assert client.get("/api/products", params={"page_size": 500}).status_code == 422  # bounded
    assert client.get("/api/products/999999").status_code == 404


# ---------------------------------------------------------------- vendor CRUD
def test_vendor_product_crud_and_validation(client, vendor1):
    category_id = client.get("/api/categories").json()[0]["id"]
    good = {"name": "Phone Stand", "description": "Aluminium", "price": 349.5, "category_id": category_id, "quantity": 12}

    for bad in ({"price": 0}, {"price": -5}, {"quantity": -1}, {"name": "x"}, {"category_id": 9999}):
        assert client.post("/api/vendor/products", json={**good, **bad}, headers=vendor1).status_code == 422, bad

    created = client.post("/api/vendor/products", json=good, headers=vendor1)
    assert created.status_code == 201
    pid = created.json()["id"]
    assert created.json()["stock"] == 12 and created.json()["price"] == 349.5

    updated = client.put(f"/api/vendor/products/{pid}", json={"price": 399, "quantity": 30}, headers=vendor1).json()
    assert updated["price"] == 399 and updated["stock"] == 30 and updated["name"] == "Phone Stand"

    assert client.delete(f"/api/vendor/products/{pid}", headers=vendor1).json() == {"deleted": True, "archived": False}
    assert client.get(f"/api/products/{pid}").status_code == 404


def test_vendor_cannot_touch_another_vendors_product(client, vendor1):
    others = product_id(client, "Water Bottle")  # belongs to HomeHaven
    assert client.put(f"/api/vendor/products/{others}", json={"price": 1}, headers=vendor1).status_code == 404
    assert client.delete(f"/api/vendor/products/{others}", headers=vendor1).status_code == 404


def test_deleting_an_ordered_product_archives_it(client, vendor1, customer):
    pid = product_id(client, "Power Bank")
    client.post("/api/orders/checkout", json={"items": [{"product_id": pid, "quantity": 1}], "shipping_address": "12 Test Street, Vizag"}, headers=customer)
    assert client.delete(f"/api/vendor/products/{pid}", headers=vendor1).json() == {"deleted": False, "archived": True}
    assert client.get(f"/api/products/{pid}").status_code == 404  # hidden from shoppers...
    assert any(not p["is_active"] for p in client.get("/api/vendor/products", headers=vendor1).json())  # ...but kept


# ---------------------------------------------------------------- checkout + split
def _checkout(client, customer, lines, method="cod"):
    return client.post(
        "/api/orders/checkout",
        json={"items": [{"product_id": pid, "quantity": q} for pid, q in lines], "shipping_address": "12 Test Street, Vizag", "payment_method": method},
        headers=customer,
    )


def test_checkout_splits_order_by_vendor_and_computes_commission(client, customer, admin):
    earbuds = product_id(client, "Earbuds")  # TechNest  1999, 10 %
    bottle = product_id(client, "Water Bottle")  # HomeHaven 449, 12 %
    r = _checkout(client, customer, [(earbuds, 2), (bottle, 3)], method="mock_card")
    assert r.status_code == 201, r.text
    order = r.json()

    assert order["total_amount"] == 2 * 1999 + 3 * 449  # 5345
    assert order["status"] == "placed"
    assert order["payment"]["status"] == "paid" and order["payment"]["method"] == "mock_card"
    assert {i["vendor_name"] for i in order["items"]} == {"TechNest Electronics", "HomeHaven Living"}

    commissions = {c["vendor_name"]: c for c in client.get("/api/admin/commissions", headers=admin).json() if c["order_id"] == order["id"]}
    tech, home = commissions["TechNest Electronics"], commissions["HomeHaven Living"]
    assert (tech["gross_amount"], tech["commission_amount"], tech["vendor_payout"]) == (3998.0, 399.8, 3598.2)
    assert (home["gross_amount"], home["commission_amount"], home["vendor_payout"]) == (1347.0, 161.64, 1185.36)
    for c in (tech, home):  # fee + payout always add back up to the gross
        assert round(c["commission_amount"] + c["vendor_payout"], 2) == c["gross_amount"]

    # stock was reduced
    assert client.get(f"/api/products/{earbuds}").json()["stock"] == 38
    assert client.get(f"/api/products/{bottle}").json()["stock"] == 77


def test_checkout_merges_duplicate_lines_and_rejects_overselling(client, customer):
    pid = product_id(client, "Smart Fitness Band")  # stock 25
    assert _checkout(client, customer, [(pid, 20), (pid, 10)]).status_code == 409  # 30 > 25 once merged
    assert client.get(f"/api/products/{pid}").json()["stock"] == 25  # nothing was taken

    ok = _checkout(client, customer, [(pid, 20), (pid, 5)])
    assert ok.status_code == 201 and ok.json()["items"][0]["quantity"] == 25
    assert client.get(f"/api/products/{pid}").json()["in_stock"] is False
    assert _checkout(client, customer, [(pid, 1)]).status_code == 409


def test_checkout_validation(client, customer):
    pid = product_id(client, "Charger")
    assert client.post("/api/orders/checkout", json={"items": [], "shipping_address": "12 Test Street"}, headers=customer).status_code == 422
    assert _checkout(client, customer, [(pid, 0)]).status_code == 422
    assert _checkout(client, customer, [(999999, 1)]).status_code == 409
    assert client.post("/api/orders/checkout", json={"items": [{"product_id": pid, "quantity": 1}], "shipping_address": "x"}, headers=customer).status_code == 422
    assert client.post("/api/orders/checkout", json={"items": [{"product_id": pid, "quantity": 1}], "shipping_address": "12 Test Street, Vizag"}).status_code == 401


def test_customers_only_see_their_own_orders(client, customer):
    order_id = _checkout(client, customer, [(product_id(client, "Charger"), 1)]).json()["id"]
    assert [o["id"] for o in client.get("/api/orders", headers=customer).json()] == [order_id]

    other = client.post("/api/auth/register", json={"email": "other@example.com", "password": "longenough1", "full_name": "Other"}).json()
    other_headers = {"Authorization": f"Bearer {other['access_token']}"}
    assert client.get("/api/orders", headers=other_headers).json() == []
    assert client.get(f"/api/orders/{order_id}", headers=other_headers).status_code == 404


# ---------------------------------------------------------------- vendor fulfils orders
def test_vendors_only_see_and_update_their_own_items(client, customer, vendor1, vendor2):
    earbuds, bottle = product_id(client, "Earbuds"), product_id(client, "Water Bottle")
    _checkout(client, customer, [(earbuds, 1), (bottle, 1)])

    mine = client.get("/api/vendor/orders", headers=vendor1).json()
    assert [i["product_name"] for i in mine] == ["Wireless Earbuds Pro"]
    assert mine[0]["allowed_next"] == ["cancelled", "confirmed"] and mine[0]["customer_name"] == "Demo Customer"

    theirs = client.get("/api/vendor/orders", headers=vendor2).json()[0]["id"]
    assert client.patch(f"/api/vendor/order-items/{theirs}/status", json={"status": "confirmed"}, headers=vendor1).status_code == 404


def test_status_workflow_is_enforced(client, customer, vendor1):
    _checkout(client, customer, [(product_id(client, "Charger"), 1)])
    item = client.get("/api/vendor/orders", headers=vendor1).json()[0]["id"]
    url = f"/api/vendor/order-items/{item}/status"

    assert client.patch(url, json={"status": "delivered"}, headers=vendor1).status_code == 409  # can't skip steps
    assert client.patch(url, json={"status": "bogus"}, headers=vendor1).status_code == 422
    for step in ("confirmed", "shipped", "delivered"):
        assert client.patch(url, json={"status": step}, headers=vendor1).json()["status"] == step
    assert client.patch(url, json={"status": "cancelled"}, headers=vendor1).status_code == 409  # finished is final


def test_cancelling_restocks_refunds_and_recalculates_commission(client, customer, vendor1, admin):
    earbuds, charger = product_id(client, "Earbuds"), product_id(client, "Charger")  # 1999 and 699, both TechNest
    order = _checkout(client, customer, [(earbuds, 1), (charger, 2)], method="mock_card").json()  # total 3397
    items = {i["product_name"]: i["id"] for i in client.get("/api/vendor/orders", headers=vendor1).json()}

    r = client.patch(f"/api/vendor/order-items/{items['USB-C Fast Charger 33W']}/status", json={"status": "cancelled"}, headers=vendor1)
    assert r.status_code == 200

    assert client.get(f"/api/products/{charger}").json()["stock"] == 100  # restocked
    after = client.get(f"/api/orders/{order['id']}", headers=customer).json()
    assert after["total_amount"] == 1999
    assert after["payment"]["refunded_amount"] == 1398 and after["payment"]["status"] == "partially_refunded"
    commission = next(c for c in client.get("/api/admin/commissions", headers=admin).json() if c["order_id"] == order["id"])
    assert (commission["gross_amount"], commission["commission_amount"], commission["vendor_payout"]) == (1999.0, 199.9, 1799.1)


def test_settlement_only_after_delivery(client, customer, vendor1, admin):
    _checkout(client, customer, [(product_id(client, "Charger"), 1)])
    item = client.get("/api/vendor/orders", headers=vendor1).json()[0]["id"]

    assert client.post("/api/admin/settlements/run", headers=admin).json()["settled_count"] == 0  # nothing delivered yet
    for step in ("confirmed", "shipped", "delivered"):
        client.patch(f"/api/vendor/order-items/{item}/status", json={"status": step}, headers=vendor1)

    run = client.post("/api/admin/settlements/run", headers=admin).json()
    assert run == {"settled_count": 1, "total_vendor_payout": 629.1, "total_commission": 69.9}
    assert client.post("/api/admin/settlements/run", headers=admin).json()["settled_count"] == 0  # idempotent

    earnings = client.get("/api/vendor/earnings", headers=vendor1).json()
    assert earnings == {"gross": 699.0, "commission": 69.9, "net_payout": 629.1, "pending_payout": 0.0, "settled_payout": 629.1}
    # cash on delivery is collected on the last delivery
    assert client.get("/api/admin/orders", headers=admin).json()[0]["payment"]["status"] == "paid"


def test_cod_is_paid_when_a_cancel_completes_the_order(client, customer, vendor1, vendor2):
    # Vendor 1 delivers the earbuds first, then vendor 2 cancels the bottle: nothing is left to deliver,
    # so the cash collected for the earbuds settles the order.
    order = _checkout(client, customer, [(product_id(client, "Earbuds"), 1), (product_id(client, "Water Bottle"), 1)]).json()
    earbuds = client.get("/api/vendor/orders", headers=vendor1).json()[0]["id"]
    bottle = client.get("/api/vendor/orders", headers=vendor2).json()[0]["id"]
    for step in ("confirmed", "shipped", "delivered"):
        client.patch(f"/api/vendor/order-items/{earbuds}/status", json={"status": step}, headers=vendor1)
    assert client.get(f"/api/orders/{order['id']}", headers=customer).json()["payment"]["status"] == "pending"

    client.patch(f"/api/vendor/order-items/{bottle}/status", json={"status": "cancelled"}, headers=vendor2)
    after = client.get(f"/api/orders/{order['id']}", headers=customer).json()
    assert after["status"] == "delivered"
    assert after["payment"]["status"] == "paid" and after["payment"]["amount"] == 1999.0


# ---------------------------------------------------------------- admin
def test_admin_dashboard_and_category_management(client, admin, customer):
    _checkout(client, customer, [(product_id(client, "Charger"), 1)])
    stats = client.get("/api/admin/stats", headers=admin).json()
    assert stats["orders"] == 1 and stats["products"] == 8 and stats["vendors_pending"] == 1 and stats["customers"] == 1
    assert stats["gross_sales"] == 699.0 and stats["platform_commission"] == 69.9

    created = client.post("/api/admin/categories", json={"name": "Toys"}, headers=admin)
    assert created.status_code == 201 and created.json()["slug"] == "toys"
    assert client.post("/api/admin/categories", json={"name": "toys"}, headers=admin).status_code == 409  # case-insensitive
    assert client.put(f"/api/admin/categories/{created.json()['id']}", json={"name": "Toys & Games"}, headers=admin).json()["slug"] == "toys-games"
    assert client.delete(f"/api/admin/categories/{created.json()['id']}", headers=admin).json() == {"deleted": True}

    busy = client.get("/api/categories").json()[0]["id"]  # a seeded category that has products
    assert client.delete(f"/api/admin/categories/{busy}", headers=admin).status_code == 409


def test_admin_can_adjust_commission_for_future_orders_only(client, admin, customer):
    vendor = next(v for v in client.get("/api/admin/vendors", headers=admin).json() if v["shop_name"] == "TechNest Electronics")
    charger = product_id(client, "Charger")
    _checkout(client, customer, [(charger, 1)])  # at 10 %
    assert client.patch(f"/api/admin/vendors/{vendor['id']}/commission", json={"commission_rate": 20}, headers=admin).json()["commission_rate"] == 20
    _checkout(client, customer, [(charger, 1)])  # at 20 %

    rates = sorted(c["commission_rate"] for c in client.get("/api/admin/commissions", headers=admin).json())
    assert rates == [10.0, 20.0]
    assert client.patch(f"/api/admin/vendors/{vendor['id']}/commission", json={"commission_rate": 90}, headers=admin).status_code == 422


def test_admin_sees_all_orders_and_can_hide_products(client, admin, customer):
    pid = product_id(client, "Charger")
    _checkout(client, customer, [(pid, 1)])
    orders = client.get("/api/admin/orders", headers=admin).json()
    assert len(orders) == 1 and orders[0]["customer_name"] == "Demo Customer"

    assert client.patch(f"/api/admin/products/{pid}/active", params={"is_active": False}, headers=admin).json()["is_active"] is False
    assert client.get(f"/api/products/{pid}").status_code == 404
    assert len(client.get("/api/admin/products", headers=admin).json()) == 8  # admin still sees it
