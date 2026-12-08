"""LedgerService backed by the deployed contracts, via web3.py (ADR-0006).

WP0 provides the plumbing (connection, signing with custodial demo keys, decoding Solidity custom
errors into LedgerError, time travel) and two worked examples (`register_participant`,
`participant`). The remaining methods are filled in on Thursday:
- WP1: registry methods            (marked "WP1")
- WP2: batch methods + events()     (marked "WP2")

Done = `LEDGER_TEST_CHAIN=1 pytest` passes (tests/test_ledger_contract.py against a running node
with freshly deployed contracts).

Deployment file (written by contracts/scripts/deploy.ts):
    {
      "chainId": 31337,
      "contracts": {
        "TimberRegistry": {"address": "0x...", "abi": [...]},
        "BatchToken":     {"address": "0x...", "abi": [...]}
      }
    }
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from eth_abi import decode as abi_decode
from eth_account import Account
from web3 import Web3
from web3.exceptions import ContractCustomError, ContractLogicError

from app import accounts
from app.ledger.base import (
    Batch,
    LedgerError,
    LedgerEvent,
    LedgerService,
    Output,
    Participant,
    Permit,
    Plot,
    Role,
)

ROLE_IDS: dict[Role, bytes] = {r: Web3.keccak(text=r.value) for r in Role}
ROLE_BY_ID: dict[bytes, Role] = {v: k for k, v in ROLE_IDS.items()}


def role_id(role: Role) -> bytes:
    return ROLE_IDS[Role(role)]


def hash_to_bytes(h: str) -> bytes:
    """ "0x…" (64 hex) -> bytes32."""
    return bytes.fromhex(h.removeprefix("0x").rjust(64, "0"))


def bytes_to_hash(b: bytes) -> str:
    return "0x" + bytes(b).hex()


class ChainLedger(LedgerService):
    def __init__(self, rpc_url: str, deployment_file: Path):
        if not Path(deployment_file).is_file():
            raise FileNotFoundError(
                f"{deployment_file} not found — start the node and deploy first "
                "(`python dev.py`), or run with LEDGER=fake."
            )
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
        if not self.w3.is_connected():
            raise ConnectionError(f"no Ethereum node at {rpc_url} — is `npx hardhat node` running?")
        deployment = json.loads(Path(deployment_file).read_text(encoding="utf-8"))
        c = deployment["contracts"]
        self.registry = self.w3.eth.contract(
            address=Web3.to_checksum_address(c["TimberRegistry"]["address"]),
            abi=c["TimberRegistry"]["abi"],
        )
        self.batch_token = self.w3.eth.contract(
            address=Web3.to_checksum_address(c["BatchToken"]["address"]),
            abi=c["BatchToken"]["abi"],
        )
        self._errors = _error_selectors(c["TimberRegistry"]["abi"] + c["BatchToken"]["abi"])

    # ================================================================== plumbing
    def _transact(self, actor: str, fn) -> Any:
        """Sign `fn` (a bound contract function) as `actor`, send it, wait for the receipt.
        Reverts become LedgerError(code=<custom error name>)."""
        acc = accounts.account(actor)
        try:
            tx = fn.build_transaction(  # estimates gas → surfaces reverts before sending
                {"from": acc.address, "nonce": self.w3.eth.get_transaction_count(acc.address)}
            )
            signed = Account.sign_transaction(tx, acc.private_key)
            tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
            receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash)
        except (ContractCustomError, ContractLogicError) as e:
            raise self._decode_error(e) from e
        if receipt["status"] != 1:
            raise LedgerError("Reverted", f"transaction {tx_hash.hex()} reverted")
        return receipt

    def _call(self, fn) -> Any:
        """Call a view function; reverts become LedgerError."""
        try:
            return fn.call()
        except (ContractCustomError, ContractLogicError) as e:
            raise self._decode_error(e) from e

    def _decode_error(self, e: Exception) -> LedgerError:
        data = getattr(e, "data", None)
        if isinstance(data, str) and data.startswith("0x") and len(data) >= 10:
            raw = bytes.fromhex(data[2:])
            entry = self._errors.get(raw[:4])
            if entry:
                name, arg_names, arg_types = entry
                try:
                    values = abi_decode(arg_types, raw[4:])
                except Exception:  # noqa: BLE001 - details are best-effort
                    values = ()
                return LedgerError(name, **dict(zip(arg_names, values, strict=False)))
        return LedgerError("Reverted", str(e))

    @staticmethod
    def _event_args(receipt, contract, event_name: str) -> list[dict[str, Any]]:
        """Decoded args of every `event_name` emitted in `receipt` (e.g. to get a new id)."""
        event = getattr(contract.events, event_name)()
        return [dict(log["args"]) for log in event.process_receipt(receipt)]

    def now(self) -> int:
        return int(self.w3.eth.get_block("latest")["timestamp"])

    def advance_time(self, seconds: int) -> None:
        self.w3.provider.make_request("evm_increaseTime", [seconds])
        self.w3.provider.make_request("evm_mine", [])

    def snapshot(self) -> str:
        """Test helper: EVM snapshot id (see tests/conftest.py)."""
        return self.w3.provider.make_request("evm_snapshot", [])["result"]

    def revert_to(self, snapshot_id: str) -> None:
        self.w3.provider.make_request("evm_revert", [snapshot_id])

    # ================================================================== worked examples (WP0)
    def register_participant(self, actor: str, account: str, role: Role, name: str) -> None:
        fn = self.registry.functions.registerParticipant(
            Web3.to_checksum_address(account), role_id(role), name
        )
        self._transact(actor, fn)

    def participant(self, address: str) -> Participant | None:
        name, role = self._call(
            self.registry.functions.participant(Web3.to_checksum_address(address))
        )
        role = bytes(role)
        if role == b"\x00" * 32:
            return None
        return Participant(Web3.to_checksum_address(address), name, ROLE_BY_ID[role])

    # ================================================================== WP1: registry
    def participants(self) -> list[Participant]:
        raise NotImplementedError("WP1: read ParticipantRegistered events, then participant()")

    def register_plot(self, actor: str, geo_hash: str, label: str) -> int:
        # Hint: receipt = self._transact(actor, self.registry.functions.registerPlot(
        #           hash_to_bytes(geo_hash), label))
        #       return self._event_args(receipt, self.registry, "PlotRegistered")[0]["plotId"]
        raise NotImplementedError("WP1")

    def record_check(self, actor: str, plot_id: int, passed: bool, evidence_hash: str) -> None:
        raise NotImplementedError("WP1")

    def record_permit(
        self, actor, harvester, plot_ids, planned_volumes, valid_until, doc_hash
    ) -> int:
        raise NotImplementedError("WP1")

    def get_plot(self, plot_id: int) -> Plot:
        raise NotImplementedError("WP1")

    def plot_count(self) -> int:
        raise NotImplementedError("WP1")

    def get_permit(self, permit_id: int) -> Permit:
        raise NotImplementedError("WP1")

    def permit_count(self) -> int:
        raise NotImplementedError("WP1")

    def permit_covers_plot(self, permit_id: int, plot_id: int) -> bool:
        raise NotImplementedError("WP1")

    def latest_permit_of(self, plot_id: int) -> int:
        raise NotImplementedError("WP1")

    def is_permit_valid(self, permit_id: int) -> bool:
        raise NotImplementedError("WP1")

    def is_plot_compliant(self, plot_id: int) -> bool:
        raise NotImplementedError("WP1")

    # ================================================================== WP2: batches
    def mint_from_permit(self, actor, permit_id, plot_ids, volumes, species, doc_hash) -> int:
        raise NotImplementedError("WP2")

    def offer(self, actor: str, token_id: int, to: str) -> None:
        raise NotImplementedError("WP2")

    def cancel_offer(self, actor: str, token_id: int) -> None:
        raise NotImplementedError("WP2")

    def accept(self, actor: str, token_id: int) -> None:
        raise NotImplementedError("WP2")

    def transform(self, actor, input_ids, outputs: list[Output], doc_hash) -> list[int]:
        raise NotImplementedError("WP2")

    def get_batch(self, token_id: int) -> Batch:
        # Note: Batch also needs holder (ownerOf) and pending_offer (pendingOffer → None if 0x0).
        raise NotImplementedError("WP2")

    def batch_count(self) -> int:
        raise NotImplementedError("WP2")

    def is_eudr_ready(self, token_id: int) -> bool:
        raise NotImplementedError("WP2")

    def events(self, token_id: int | None = None) -> list[LedgerEvent]:
        # Domain events from both contracts (see LedgerEvent docstring), sorted by
        # (block, log_index). Convert bytes32 role ids to Role names like FakeLedger does.
        raise NotImplementedError("WP2")


def _canonical_type(inp: dict) -> str:
    t = inp["type"]
    if t.startswith("tuple"):
        inner = ",".join(_canonical_type(c) for c in inp["components"])
        return f"({inner}){t[5:]}"
    return t


def _error_selectors(abi: list[dict]) -> dict[bytes, tuple[str, list[str], list[str]]]:
    out = {}
    for entry in abi:
        if entry.get("type") != "error":
            continue
        types = [_canonical_type(i) for i in entry.get("inputs", [])]
        names = [i.get("name") or f"arg{n}" for n, i in enumerate(entry.get("inputs", []))]
        selector = Web3.keccak(text=f"{entry['name']}({','.join(types)})")[:4]
        out[bytes(selector)] = (entry["name"], names, types)
    return out
