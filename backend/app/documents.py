"""Off-chain document store, addressed by SHA-256 (ADR-0005).

Only the hash goes on-chain; the file (permit, delivery note, sawing report, GeoJSON, satellite
evidence report ...) lives here under that hash. "Verifying a document" means: hash the bytes you
hold and compare with the hash recorded on-chain (see `on_chain_hashes`). Storage is
content-addressed, so a stored file can never silently differ from the hash it is filed under;
`status()` also re-hashes on read to detect tampering on disk.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import Request

from app.hashing import sha256_hex
from app.ledger.base import ZERO_HASH, LedgerService

HASH_RE = re.compile(r"^0x[0-9a-f]{64}$")


def canonical_json(obj: Any) -> bytes:
    """Same canonical form as app.hashing.sha256_json, so sha256_hex(canonical_json(x)) ==
    sha256_json(x) — the on-chain hash of a JSON document equals the hash of the stored file."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")


def normalize_hash(h: str) -> str:
    h = h.strip().lower()
    if not HASH_RE.match(h):
        raise ValueError("a hash is '0x' followed by 64 hex characters")
    return h


@dataclass(frozen=True)
class StoredDocument:
    hash: str
    name: str
    size: int


class DocumentStore:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, h: str) -> Path:
        # `normalize_hash` guarantees hex only -> no path traversal.
        return self.root / (normalize_hash(h)[2:] + ".bin")

    def put(self, data: bytes, name: str = "document") -> str:
        h = sha256_hex(data)
        path = self._path(h)
        if not path.exists():
            path.write_bytes(data)
            path.with_suffix(".name").write_text(Path(name).name or "document", encoding="utf-8")
        return h

    def put_json(self, obj: Any, name: str = "document.json") -> str:
        return self.put(canonical_json(obj), name)

    def get(self, h: str) -> bytes | None:
        """The stored bytes, or None if missing or corrupted (content no longer matches hash)."""
        try:
            path = self._path(h)
        except ValueError:
            return None
        if not path.is_file():
            return None
        data = path.read_bytes()
        return data if sha256_hex(data) == h.lower() else None

    def get_json(self, h: str) -> Any | None:
        data = self.get(h)
        if data is None:
            return None
        try:
            return json.loads(data)
        except ValueError:
            return None

    def name(self, h: str) -> str:
        p = self._path(h).with_suffix(".name")
        return p.read_text(encoding="utf-8") if p.is_file() else "document"

    def status(self, h: str) -> str:
        """'verified' (stored and re-hashes to `h`), 'corrupt' or 'missing'."""
        if h == ZERO_HASH:
            return "missing"
        try:
            path = self._path(h)
        except ValueError:
            return "missing"
        if not path.is_file():
            return "missing"
        return "verified" if self.get(h) is not None else "corrupt"

    def list(self) -> list[StoredDocument]:
        out = []
        for p in sorted(self.root.glob("*.bin")):
            h = "0x" + p.stem
            out.append(StoredDocument(h, self.name(h), p.stat().st_size))
        return out


def default_store() -> DocumentStore:
    """The store under DATA_DIR/documents — shared by the web app and the seed scripts."""
    from app.config import get_settings

    return DocumentStore(get_settings().data_dir / "documents")


# --- module-level helpers used by the WP3 routes (plots, harvest, transform) -------------------
def store(data: bytes, name: str = "upload") -> str:
    """Save bytes in the default store under their hash; returns "0x" + 64 hex. Idempotent."""
    return default_store().put(data, name)


def store_json(obj: Any, name: str = "document.json") -> str:
    """Store a JSON record in canonical form, so the file hash == app.hashing.sha256_json(obj)."""
    return default_store().put_json(obj, name)


def path_for(doc_hash: str) -> Path | None:
    """Local file for a hash if it is stored here and still matches the hash, else None."""
    try:
        store_ = default_store()
        return store_._path(doc_hash) if store_.status(doc_hash) == "verified" else None
    except ValueError:
        return None


def get_documents(request: Request) -> DocumentStore:
    return request.app.state.documents


def on_chain_hashes(ledger: LedgerService) -> dict[str, list[str]]:
    """Every document hash recorded on-chain -> human descriptions of where it is used."""
    refs: dict[str, list[str]] = {}

    def add(h: str, what: str) -> None:
        if h and h != ZERO_HASH:
            refs.setdefault(h.lower(), []).append(what)

    for p in ledger.list_plots():
        add(p.geo_hash, f"plot #{p.id} ({p.label}) — geolocation")
        if p.check_done:
            add(p.evidence_hash, f"plot #{p.id} ({p.label}) — satellite check evidence")
    for pm in ledger.list_permits():
        add(pm.doc_hash, f"permit #{pm.id} — permit document")
    for b in ledger.list_batches():
        add(b.doc_hash, f"batch #{b.id} — delivery note / sawing report")
    return refs
