#!/usr/bin/env python3
"""One-command development launcher (Linux, macOS, Windows).

    python dev.py            local Hardhat chain + deploy contracts + demo data + web app
    python dev.py --fake     web app on the in-memory fake ledger (no Node.js needed)

Options: --port 8000, --no-seed, --no-reload. Stop with Ctrl+C.
Run it with the Python from your virtual environment (see README.md).
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CONTRACTS = ROOT / "contracts"
BACKEND = ROOT / "backend"
HARDHAT_CLI = CONTRACTS / "node_modules" / "hardhat" / "dist" / "src" / "cli.js"
DEPLOY_SCRIPT = CONTRACTS / "scripts" / "deploy.ts"
NODE_LOG = CONTRACTS / "hardhat-node.log"
RPC_PORT = 8545


def say(msg: str) -> None:
    print(f"[dev] {msg}", flush=True)


def fail(msg: str) -> None:
    print(f"[dev] ERROR: {msg}", file=sys.stderr, flush=True)
    sys.exit(1)


def port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def wait_for_port(port: int, seconds: float, proc: subprocess.Popen | None = None) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if port_open(port):
            return True
        if proc is not None and proc.poll() is not None:
            return False
        time.sleep(0.3)
    return False


def check_python_deps() -> None:
    try:
        import fastapi  # noqa: F401
        import uvicorn  # noqa: F401
        import web3  # noqa: F401
    except ImportError:
        fail(
            "Python packages missing. Activate your virtual environment and run:\n"
            "    pip install -r backend/requirements.txt"
        )


def hardhat(*args: str) -> list[str]:
    node = shutil.which("node")
    if node is None:
        fail("Node.js not found. Install Node.js 22 LTS, or use `python dev.py --fake`.")
    if not HARDHAT_CLI.is_file():
        fail("Contract dependencies missing. Run:\n    npm install --prefix contracts")
    return [node, str(HARDHAT_CLI), *args]


def start_chain() -> subprocess.Popen | None:
    """Start `hardhat node` unless something already listens on 8545. Returns the process."""
    if port_open(RPC_PORT):
        say(f"Reusing the node already running on port {RPC_PORT}.")
        return None
    say(f"Starting local Hardhat chain (log: {NODE_LOG.relative_to(ROOT)}) ...")
    log = NODE_LOG.open("w", encoding="utf-8")
    proc = subprocess.Popen(hardhat("node"), cwd=CONTRACTS, stdout=log, stderr=subprocess.STDOUT)
    if not wait_for_port(RPC_PORT, 60, proc):
        proc.terminate()
        fail(f"Hardhat node did not start — see {NODE_LOG}")
    return proc


def require_deploy_script() -> None:
    if not DEPLOY_SCRIPT.is_file():
        fail(
            "contracts/scripts/deploy.ts does not exist yet (work package WP1).\n"
            "    Until then use: python dev.py --fake"
        )


def deploy() -> None:
    say("Deploying contracts ...")
    r = subprocess.run(hardhat("run", "scripts/deploy.ts", "--network", "localhost"), cwd=CONTRACTS)
    if r.returncode != 0:
        fail("Deployment failed (see output above).")


def seed(env: dict[str, str]) -> None:
    say("Loading the demo scenario (plots A–D -> E-1/E-2 + negative cases) ...")
    r = subprocess.run([sys.executable, "-m", "app.demo_scenario"], cwd=BACKEND, env=env)
    if r.returncode != 0:
        say("WARNING: demo data could not be loaded (ChainLedger incomplete?). Continuing.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--fake", action="store_true", help="in-memory ledger, no blockchain")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-seed", action="store_true", help="start with an empty ledger")
    ap.add_argument("--no-reload", action="store_true", help="disable auto-reload on code change")
    args = ap.parse_args()

    check_python_deps()
    env = {
        **os.environ,
        "LEDGER": "fake" if args.fake else "chain",
        "SEED": "0" if args.no_seed else "full",
        "PYTHONUTF8": "1",
    }
    chain: subprocess.Popen | None = None
    try:
        if not args.fake:
            require_deploy_script()
            chain = start_chain()
            deploy()
            if not args.no_seed:
                seed(env)
        say(f"Web app: http://127.0.0.1:{args.port}  ({env['LEDGER']} ledger) — Ctrl+C to stop")
        cmd = [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(args.port)]
        if not args.no_reload:
            cmd.append("--reload")
        subprocess.run(cmd, cwd=BACKEND, env=env)
    except KeyboardInterrupt:
        pass
    finally:
        if chain is not None:
            say("Stopping Hardhat node ...")
            chain.terminate()
            try:
                chain.wait(10)
            except subprocess.TimeoutExpired:
                chain.kill()


if __name__ == "__main__":
    main()
