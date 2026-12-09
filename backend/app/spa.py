"""Serve the built React app from the API process (single-container deploys such as Render).

With STATIC_DIR set, the whole product is one URL: /api/* and /docs are the API, everything else is the
single-page app. Unknown paths fall back to index.html so client-side routes (/compare, /vendor/...) survive
a refresh. docker-compose does the same job with nginx instead, so STATIC_DIR is unset there and in dev.
"""
import os

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

API_PREFIXES = ("api/", "mock/")


def mount_spa(app: FastAPI, directory: str) -> bool:
    """Register the SPA routes. Call this AFTER all API routers so it never shadows them."""
    root = os.path.realpath(directory)
    index = os.path.join(root, "index.html")
    if not os.path.isfile(index):
        return False

    assets = os.path.join(root, "assets")
    if os.path.isdir(assets):  # hashed JS/CSS bundles from `vite build`
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith(API_PREFIXES):
            raise HTTPException(404, "Not Found")  # a mistyped API call must not get HTML back
        candidate = os.path.realpath(os.path.join(root, path))
        inside = os.path.commonpath([root, candidate]) == root  # blocks ../ traversal
        if path and inside and os.path.isfile(candidate):
            return FileResponse(candidate)  # e.g. /favicon.svg
        return FileResponse(index)

    return True
