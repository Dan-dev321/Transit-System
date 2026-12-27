"""Tests for the web server, using pretend OpenStreetMap answers."""
import pytest

from tests import sample_osm as town
from transit import openstreetmap
from web.server import VERSION, create_app

CIRCLE = {"lat": 52.65, "lon": -7.25, "radius_m": 1000}


@pytest.fixture
def page(tmp_path):
    return create_app(tmp_path).test_client()


def test_download_then_open(page, monkeypatch):
    monkeypatch.setattr(openstreetmap, "_ask_overpass", lambda query: town.ELEMENTS)
    reply = page.post("/api/locations", json={**CIRCLE, "name": "Test Town"})
    assert reply.status_code == 201 and reply.json["id"] == "test-town"
    assert page.get("/api/locations").json == [{"id": "test-town", "name": "Test Town", "radius_m": 1000}]
    assert len(page.get("/api/locations/test-town").json["roads"]) == 3


def test_download_again_replaces_the_file(page, monkeypatch):
    monkeypatch.setattr(openstreetmap, "_ask_overpass", lambda query: town.ELEMENTS)
    page.post("/api/locations", json={**CIRCLE, "name": "Test Town"})
    monkeypatch.setattr(openstreetmap, "_ask_overpass", lambda query: [town.MAIN_STREET])
    assert page.post("/api/locations/test-town/download-again").status_code == 200
    assert len(page.get("/api/locations").json) == 1
    assert page.get("/api/locations/test-town").json["places"] == []
    assert page.post("/api/locations/nowhere/download-again").status_code == 404


def test_delete(page, monkeypatch):
    monkeypatch.setattr(openstreetmap, "_ask_overpass", lambda query: town.ELEMENTS)
    for name in ("Keep Me", "Delete Me"):
        page.post("/api/locations", json={**CIRCLE, "name": name})
    assert page.delete("/api/locations/delete-me").status_code == 200
    assert [saved["id"] for saved in page.get("/api/locations").json] == ["keep-me"]
    assert page.delete("/api/locations/delete-me").status_code == 404


def test_openstreetmap_problems_reach_the_page(page, monkeypatch):
    def fail(query):
        raise openstreetmap.OpenStreetMapError("busy")
    monkeypatch.setattr(openstreetmap, "_ask_overpass", fail)
    reply = page.post("/api/check-size", json=CIRCLE)
    assert (reply.status_code, reply.json) == (502, {"error": "busy"})


@pytest.mark.parametrize("change", [{"lat": 91}, {"lat": "nan"}, {"radius_m": 10}, {"radius_m": 10**6}, {"lon": None}])
def test_impossible_circles_are_refused(page, change):
    assert page.post("/api/check-size", json={**CIRCLE, **change}).status_code == 400


def test_missing_location(page):
    assert page.get("/api/locations/nowhere").status_code == 404


def test_page_and_server_agree_on_the_version(page):
    assert f"VERSION = {VERSION};" in page.get("/static/js/api.js").text
    assert page.get("/api/settings").json["version"] == VERSION
