"""Overselling guard under real concurrency, on PostgreSQL.

SQLite (used by the rest of the suite) has no row locks, so this can only be tested against Postgres.
It runs when QUICKCART_PG_TEST_URL points at a THROWAWAY database (its tables are dropped and recreated);
CI starts one. Locally:

    docker run -d --name qc-pgtest -e POSTGRES_USER=qc -e POSTGRES_PASSWORD=qc -e POSTGRES_DB=qc_test -p 15432:5432 postgres:16-alpine
    QUICKCART_PG_TEST_URL=postgresql+psycopg2://qc:qc@localhost:15432/qc_test python -m pytest tests/test_concurrency_pg.py
"""
import os
import threading

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import Inventory, Product, User
from app.schemas import CheckoutIn
from app.seed import seed_all
from app.services.orders import checkout

PG_URL = os.getenv("QUICKCART_PG_TEST_URL")
pytestmark = pytest.mark.skipif(not PG_URL, reason="set QUICKCART_PG_TEST_URL to a throwaway PostgreSQL database")

BUYERS = 10
ADDRESS = "12 Beach Road, Visakhapatnam 530003"


@pytest.fixture()
def pg():
    engine = create_engine(PG_URL, pool_size=BUYERS + 2)
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)  # same settings as the app
    with Session() as db:
        seed_all(db)
    yield Session
    engine.dispose()


def _set_stock(Session, quantities: dict[int, int]) -> None:
    with Session() as db:
        for pid, qty in quantities.items():
            db.scalars(select(Inventory).where(Inventory.product_id == pid)).one().quantity = qty
        db.commit()


def _stock(Session, pid: int) -> int:
    with Session() as db:
        return db.scalars(select(Inventory.quantity).where(Inventory.product_id == pid)).one()


def _race(Session, carts: list[list[tuple[int, int]]]) -> list:
    """Run one checkout per cart, all released at the same instant. Returns 'ok' or the HTTP status per cart."""
    with Session() as db:
        customer_id = db.scalars(select(User.id).where(User.role == "customer")).first()
    start = threading.Barrier(len(carts))
    outcomes: list = []

    def buy(cart):
        with Session() as db:
            customer = db.get(User, customer_id)
            payload = CheckoutIn(items=[{"product_id": p, "quantity": q} for p, q in cart], shipping_address=ADDRESS)
            start.wait()
            try:
                checkout(db, customer, payload)
                outcomes.append("ok")
            except HTTPException as e:
                outcomes.append(e.status_code)
            except Exception as e:  # e.g. a deadlock error would land here
                outcomes.append(type(e).__name__)

    threads = [threading.Thread(target=buy, args=(cart,)) for cart in carts]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    return outcomes


def _two_products(Session) -> tuple[int, int]:
    with Session() as db:
        ids = db.scalars(select(Product.id).where(Product.is_active).order_by(Product.id)).all()
    return ids[0], ids[1]


def test_ten_buyers_three_in_stock_exactly_three_orders(pg):
    pid, _ = _two_products(pg)
    _set_stock(pg, {pid: 3})

    outcomes = _race(pg, [[(pid, 1)]] * BUYERS)

    assert outcomes.count("ok") == 3, outcomes
    assert outcomes.count(409) == BUYERS - 3, outcomes  # the rest are told it's sold out
    assert _stock(pg, pid) == 0


def test_carts_listing_products_in_opposite_order_do_not_deadlock(pg):
    a, b = _two_products(pg)
    _set_stock(pg, {a: 5, b: 5})

    carts = [[(a, 1), (b, 1)] if i % 2 else [(b, 1), (a, 1)] for i in range(BUYERS)]
    outcomes = _race(pg, carts)

    assert outcomes.count("ok") == 5 and outcomes.count(409) == BUYERS - 5, outcomes
    assert _stock(pg, a) == 0 and _stock(pg, b) == 0
