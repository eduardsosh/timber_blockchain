"""Settings from environment variables (and an optional backend/.env file)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv(path: Path) -> None:
    """Minimal .env loader (KEY=VALUE lines, # comments). Real env vars win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


@dataclass(frozen=True)
class Settings:
    ledger: str
    rpc_url: str
    deployment_file: Path
    data_dir: Path
    seed: bool
    seed_full: bool  # SEED=full: whole demo story (app/demo_scenario.py), else minimal data
    session_secret: str


def get_settings() -> Settings:
    _load_dotenv(BACKEND_DIR / ".env")

    def path(name: str, default: str) -> Path:
        p = Path(os.getenv(name, default))
        return p if p.is_absolute() else (BACKEND_DIR / p).resolve()

    return Settings(
        ledger=os.getenv("LEDGER", "chain").lower(),
        rpc_url=os.getenv("RPC_URL", "http://127.0.0.1:8545"),
        deployment_file=path("DEPLOYMENT_FILE", "../contracts/deployments/localhost.json"),
        data_dir=path("DATA_DIR", "./data"),
        seed=os.getenv("SEED", "1") not in ("0", "false", "False", ""),
        seed_full=os.getenv("SEED", "1").lower() == "full",
        session_secret=os.getenv("SESSION_SECRET", "dev-only-not-secret"),
    )
