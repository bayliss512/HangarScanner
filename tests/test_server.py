"""Web service smoke tests (no run is executed)."""
import os
import tempfile

import pytest

pytest.importorskip("httpx2")
os.environ.setdefault("HANGARSCAN_RUNS", tempfile.mkdtemp(prefix="hangarscan_runs_"))

from fastapi.testclient import TestClient  # noqa: E402

import server.app as A  # noqa: E402

c = TestClient(A.app)


def test_pages_and_static():
    assert c.get("/").status_code == 200
    for f in ("app.js", "models.js", "style.css", "about.html"):
        assert c.get(f"/static/{f}").status_code == 200, f


def test_hangar_without_crane():
    r = c.get("/api/hangar.stl")
    assert r.status_code == 200 and len(r.content) > 10_000


def test_rejects_bad_upload():
    r = c.post("/api/runs", files={"file": ("x.stl", b"not an stl")}, data={"mode": "live"})
    assert r.status_code == 400


def test_unknown_run():
    assert c.get("/api/runs/does-not-exist").status_code == 404
    assert c.get("/api/runs/..%2F..%2Fetc").status_code in (400, 404)


def test_ui_is_revalidated_after_deploys():
    for path in ("/", "/static/app.js", "/static/style.css"):
        assert c.get(path).headers.get("cache-control") == "no-cache", path
