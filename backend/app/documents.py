"""Off-chain document store: files kept by SHA-256; only the hash goes on-chain (ADR-0005).

Minimal version created by WP3 so plot geometries, delivery notes and sawing reports have a home
before WP4 lands. WP4 owns this module and extends it (download route, "verify a file against a
hash" page). Keep `store`, `store_json` and `path_for` stable — WP3 routes call them (ADR-0012).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.hashing import sha256_hex


def uploads_dir() -> Path:
    d = get_settings().data_dir / "uploads"
    d.mkdir(parents=True, exist_ok=True)
    return d


def store(data: bytes) -> str:
    """Save bytes under their hash; returns "0x" + 64 hex. Idempotent."""
    h = sha256_hex(data)
    path = uploads_dir() / h[2:]
    if not path.exists():
        path.write_bytes(data)
    return h


def canonical_json(obj: Any) -> bytes:
    """Same canonical form as app.hashing.sha256_json, so stored file hash == sha256_json(obj)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def store_json(obj: Any) -> str:
    """Store a JSON record (generated delivery note, check evidence, ...) in canonical form."""
    return store(canonical_json(obj))


def path_for(doc_hash: str) -> Path | None:
    """Local file for a hash, or None if this server never stored it."""
    name = doc_hash.lower().removeprefix("0x")
    if len(name) != 64 or any(c not in "0123456789abcdef" for c in name):
        return None
    path = uploads_dir() / name
    return path if path.is_file() else None
