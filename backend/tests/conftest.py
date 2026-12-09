"""Fixtures. `ledger` runs every test against FakeLedger, and also against ChainLedger when
LEDGER_TEST_CHAIN=1 (needs `npx hardhat node` running with freshly deployed contracts; each test
runs inside an EVM snapshot that is reverted afterwards)."""

from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.ledger.base import LedgerService
from app.ledger.fake import FakeLedger

BACKENDS = ["fake"] + (["chain"] if os.getenv("LEDGER_TEST_CHAIN") == "1" else [])


@pytest.fixture(params=BACKENDS)
def ledger(request) -> LedgerService:
    if request.param == "fake":
        yield FakeLedger()
        return
    from app.ledger.chain import ChainLedger

    s = get_settings()
    chain = ChainLedger(s.rpc_url, s.deployment_file)
    snap = chain.snapshot()
    try:
        yield chain
    finally:
        chain.revert_to(snap)


@pytest.fixture
def client(monkeypatch, tmp_path):
    """Web app on a seeded FakeLedger; uploaded documents go to a temporary directory."""
    monkeypatch.setenv("LEDGER", "fake")
    monkeypatch.setenv("SEED", "1")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c


@pytest.fixture(autouse=True)
def _isolated_data_dir(tmp_path, monkeypatch):
    """Never write documents into the developer's backend/data during tests."""
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
