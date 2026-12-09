"""The single-container image serves the React build from the API (app/spa.py)."""
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.spa import mount_spa


def _app(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<div id=root></div>", encoding="utf-8")
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path.parent / "secret.txt").write_text("do not serve", encoding="utf-8")
    app = FastAPI()

    @app.get("/api/ping")
    def ping():
        return {"ok": True}

    assert mount_spa(app, str(tmp_path))
    return TestClient(app)


def test_api_routes_win_and_unknown_api_paths_stay_404(tmp_path):
    c = _app(tmp_path)
    assert c.get("/api/ping").json() == {"ok": True}
    r = c.get("/api/does-not-exist")
    assert r.status_code == 404 and "root" not in r.text  # JSON 404, not the web app
    assert c.get("/mock/blinkit/nope").status_code == 404
    assert c.get("/openapi.json").status_code == 200


def test_static_files_and_client_side_routes(tmp_path):
    c = _app(tmp_path)
    assert c.get("/").text == "<div id=root></div>"
    assert c.get("/compare").text == "<div id=root></div>"  # deep link survives a refresh
    assert c.get("/vendor/orders").text == "<div id=root></div>"
    assert c.get("/assets/app.js").text == "console.log(1)"
    assert c.get("/favicon.svg").text == "<svg/>"
    assert "do not serve" not in c.get("/..%2Fsecret.txt").text  # no path traversal


def test_no_build_means_no_routes(tmp_path):
    assert mount_spa(FastAPI(), str(tmp_path)) is False  # empty folder: nothing mounted
