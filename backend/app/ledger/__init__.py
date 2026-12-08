"""Ledger implementations behind one interface. Use `create_ledger(settings)`."""

from __future__ import annotations

from app.config import Settings
from app.ledger.base import LedgerError, LedgerService

__all__ = ["LedgerError", "LedgerService", "create_ledger"]


def create_ledger(settings: Settings) -> LedgerService:
    if settings.ledger == "fake":
        from app.ledger.fake import FakeLedger

        return FakeLedger()
    if settings.ledger == "chain":
        from app.ledger.chain import ChainLedger

        return ChainLedger(settings.rpc_url, settings.deployment_file)
    raise ValueError(f"LEDGER must be 'fake' or 'chain', got {settings.ledger!r}")
