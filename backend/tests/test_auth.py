from conftest import CUSTOMER, VENDOR1, VENDOR3, login


def test_register_login_and_me(client):
    r = client.post("/api/auth/register", json={"email": "New.User@Example.com", "password": "longenough1", "full_name": "New User"})
    assert r.status_code == 201
    body = r.json()
    assert body["user"]["role"] == "customer"
    assert body["user"]["email"] == "new.user@example.com"  # normalised to lower-case

    headers = login(client, ("new.user@example.com", "longenough1"))
    me = client.get("/api/auth/me", headers=headers).json()
    assert me["full_name"] == "New User"


def test_register_rejects_duplicates_and_bad_input(client):
    payload = {"email": CUSTOMER[0], "password": "longenough1", "full_name": "Dup"}
    assert client.post("/api/auth/register", json=payload).status_code == 409
    assert client.post("/api/auth/register", json={**payload, "email": "x@example.com", "password": "short"}).status_code == 422
    assert client.post("/api/auth/register", json={**payload, "email": "not-an-email"}).status_code == 422


def test_role_cannot_be_chosen_at_signup(client):
    r = client.post(
        "/api/auth/register",
        json={"email": "sneaky@example.com", "password": "longenough1", "full_name": "Sneaky", "role": "admin"},
    )
    assert r.status_code == 201
    assert r.json()["user"]["role"] == "customer"


def test_login_failures_are_generic(client):
    wrong_pw = client.post("/api/auth/login", json={"email": CUSTOMER[0], "password": "nope-nope"})
    no_user = client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "nope-nope"})
    assert wrong_pw.status_code == no_user.status_code == 401
    assert wrong_pw.json() == no_user.json()  # can't tell which emails exist


def test_endpoints_require_the_right_role(client, customer, vendor1, admin):
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    assert client.get("/api/orders").status_code == 401

    assert client.get("/api/vendor/products", headers=customer).status_code == 403  # customer on vendor API
    assert client.get("/api/admin/vendors", headers=vendor1).status_code == 403  # vendor on admin API
    assert client.get("/api/admin/vendors", headers=customer).status_code == 403
    assert client.get("/api/orders", headers=vendor1).status_code == 403  # vendors don't shop
    assert client.get("/api/admin/vendors", headers=admin).status_code == 200


def test_vendor_signup_is_pending_until_admin_approves(client, admin):
    r = client.post(
        "/api/auth/register-vendor",
        json={"email": "shop@example.com", "password": "longenough1", "full_name": "Shop Owner", "shop_name": "Fresh Shop"},
    )
    assert r.status_code == 201
    assert r.json()["user"]["vendor_status"] == "pending"
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}

    category_id = client.get("/api/categories").json()[0]["id"]
    new_product = {"name": "Thing", "price": 10, "category_id": category_id, "quantity": 5}
    blocked = client.post("/api/vendor/products", json=new_product, headers=headers)
    assert blocked.status_code == 403 and "pending" in blocked.json()["detail"]

    vendor_id = next(v["id"] for v in client.get("/api/admin/vendors", headers=admin).json() if v["shop_name"] == "Fresh Shop")
    assert client.post(f"/api/admin/vendors/{vendor_id}/approve", headers=admin).json()["status"] == "approved"
    assert client.post("/api/vendor/products", json=new_product, headers=headers).status_code == 201


def test_rejected_or_pending_vendor_products_are_hidden(client, admin):
    vendor_ids = {v["shop_name"]: v["id"] for v in client.get("/api/admin/vendors", headers=admin).json()}
    before = client.get("/api/products", params={"page_size": 50}).json()["total"]
    assert before == 8  # only the two approved demo shops are visible

    client.post(f"/api/admin/vendors/{vendor_ids['HomeHaven Living']}/reject", headers=admin)
    after = client.get("/api/products", params={"page_size": 50}).json()["total"]
    assert after == 4

    assert login(client, VENDOR3)  # a pending vendor can still log in (to see their status)
    assert login(client, VENDOR1)
