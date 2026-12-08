"""Smoke tests for the web app on the fake ledger."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("LEDGER", "fake")
    monkeypatch.setenv("SEED", "1")
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c


def test_redirects_to_login(client):
    r = client.get("/dashboard", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_login_page_lists_companies(client):
    r = client.get("/login")
    assert r.status_code == 200 and "MežaCirte SIA" in r.text
    assert "Consortium admin" not in r.text


def test_harvester_dashboard_shows_seeded_batches(client):
    client.post("/login", data={"actor": "harvester"})
    r = client.get("/dashboard")
    assert r.status_code == 200
    assert "spruce logs" in r.text and "pine logs" in r.text and "30.0 m³" in r.text


def test_cannot_log_in_as_oracle(client):
    client.post("/login", data={"actor": "oracle"})
    assert client.get("/dashboard", follow_redirects=False).status_code == 303
