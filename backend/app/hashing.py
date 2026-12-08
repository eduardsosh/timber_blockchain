"""SHA-256 helpers. Hashes are "0x" + 64 hex chars everywhere in the backend."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def sha256_hex(data: bytes) -> str:
    return "0x" + hashlib.sha256(data).hexdigest()


def sha256_json(obj: Any) -> str:
    """Hash of a JSON value in canonical form (sorted keys, no whitespace) — e.g. GeoJSON."""
    return sha256_hex(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8"))
