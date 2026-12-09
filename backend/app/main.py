"""FastAPI application entry point.  Run:  uvicorn app.main:app --reload"""
import html
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from .config import DEV_SECRET, settings
from .database import Base, SessionLocal, engine
from .routers import admin, auth, compare, mock_platforms, orders, shop, vendor
from .seed import seed_all
from .services.collector import start_scheduler
from .spa import mount_spa

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("quickcart")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.secret_key == DEV_SECRET:
        log.warning("SECRET_KEY is the development default -- set a real one before deploying")
    # create_all is enough for this project; a larger app would use Alembic migrations.
    Base.metadata.create_all(engine)
    if settings.auto_seed:
        with SessionLocal() as db:
            seed_all(db)
    stop = None
    if settings.refresh_interval_minutes > 0:
        stop = start_scheduler(SessionLocal, settings.refresh_interval_minutes)
        log.info("price refresh scheduled every %s min", settings.refresh_interval_minutes)
    yield
    if stop is not None:
        stop.set()


app = FastAPI(
    title="QuickCart Hub API",
    description="Quick-commerce price comparison + multi-vendor marketplace (B-Power technical assessment).",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,  # we use Bearer tokens, not cookies
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (auth.router, compare.router, shop.router, orders.router, vendor.router, admin.router, mock_platforms.router):
    app.include_router(r)


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok"}


@app.get("/api/placeholder.svg", include_in_schema=False)
def placeholder_svg(emoji: str = Query("📦", max_length=8), hue: int = Query(200, ge=0, le=360)):
    """Generated product picture (emoji on a pastel tile) so the demo needs no image hosting."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">'
        f'<rect width="200" height="200" fill="hsl({hue} 70% 93%)"/>'
        f'<text x="100" y="132" font-size="96" text-anchor="middle">{html.escape(emoji)}</text></svg>'
    )
    return Response(svg, media_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


# Last, so it can never shadow an API route: in the single-container image the API also serves the React build.
if settings.static_dir and mount_spa(app, settings.static_dir):
    log.info("serving the web app from %s", settings.static_dir)
