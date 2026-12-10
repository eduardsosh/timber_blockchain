"""LedgerService backed by the deployed contracts, via web3.py (ADR-0006).

WP0 provides the plumbing (connection, signing with custodial demo keys, decoding Solidity custom
errors into LedgerError, time travel) and two worked examples (`register_participant`,
`participant`). WP1 adds the registry methods, WP2 the batch methods and events().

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

import functools
import json
from pathlib import Path
from typing import Any

from eth_abi import decode as abi_decode
from eth_account import Account
from web3 import Web3
from web3.exceptions import ContractCustomError, ContractLogicError
from web3.logs import DISCARD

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
    Status,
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
        return [dict(log["args"]) for log in event.process_receipt(receipt, errors=DISCARD)]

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
        logs = self.registry.events.ParticipantRegistered().get_logs(from_block=0)
        return [self.participant(log["args"]["account"]) for log in logs]

    def register_plot(self, actor: str, geo_hash: str, label: str) -> int:
        fn = self.registry.functions.registerPlot(hash_to_bytes(geo_hash), label)
        receipt = self._transact(actor, fn)
        return int(self._event_args(receipt, self.registry, "PlotRegistered")[0]["plotId"])

    def record_check(self, actor: str, plot_id: int, passed: bool, evidence_hash: str) -> None:
        fn = self.registry.functions.recordCheck(plot_id, passed, hash_to_bytes(evidence_hash))
        self._transact(actor, fn)

    def record_permit(
        self, actor, harvester, plot_ids, planned_volumes, valid_until, doc_hash
    ) -> int:
        fn = self.registry.functions.recordPermit(
            Web3.to_checksum_address(harvester),
            list(plot_ids),
            list(planned_volumes),
            valid_until,
            hash_to_bytes(doc_hash),
        )
        receipt = self._transact(actor, fn)
        return int(self._event_args(receipt, self.registry, "PermitRecorded")[0]["permitId"])

    def get_plot(self, plot_id: int) -> Plot:
        owner, geo_hash, label, check_done, check_passed, checked_at, evidence_hash = self._call(
            self.registry.functions.getPlot(plot_id)
        )
        return Plot(
            id=plot_id,
            owner=Web3.to_checksum_address(owner),
            geo_hash=bytes_to_hash(geo_hash),
            label=label,
            check_done=check_done,
            check_passed=check_passed,
            checked_at=int(checked_at),
            evidence_hash=bytes_to_hash(evidence_hash),
        )

    def plot_count(self) -> int:
        return int(self._call(self.registry.functions.plotCount()))

    def get_permit(self, permit_id: int) -> Permit:
        harvester, plot_ids, planned, used, valid_until, doc_hash = self._call(
            self.registry.functions.getPermit(permit_id)
        )
        return Permit(
            id=permit_id,
            harvester=Web3.to_checksum_address(harvester),
            plot_ids=[int(x) for x in plot_ids],
            planned_volumes=[int(x) for x in planned],
            used_volumes=[int(x) for x in used],
            valid_until=int(valid_until),
            doc_hash=bytes_to_hash(doc_hash),
        )

    def permit_count(self) -> int:
        return int(self._call(self.registry.functions.permitCount()))

    def permit_covers_plot(self, permit_id: int, plot_id: int) -> bool:
        return bool(self._call(self.registry.functions.permitCoversPlot(permit_id, plot_id)))

    def latest_permit_of(self, plot_id: int) -> int:
        return int(self._call(self.registry.functions.latestPermitOf(plot_id)))

    def is_permit_valid(self, permit_id: int) -> bool:
        return bool(self._call(self.registry.functions.isPermitValid(permit_id)))

    def is_plot_compliant(self, plot_id: int) -> bool:
        return bool(self._call(self.registry.functions.isPlotCompliant(plot_id)))

    # ================================================================== WP2: batches
    def mint_from_permit(self, actor, permit_id, plot_ids, volumes, species, doc_hash) -> int:
        fn = self.batch_token.functions.mintFromPermit(
            permit_id, list(plot_ids), list(volumes), species, hash_to_bytes(doc_hash)
        )
        receipt = self._transact(actor, fn)
        return int(self._event_args(receipt, self.batch_token, "BatchMinted")[0]["tokenId"])

    def offer(self, actor: str, token_id: int, to: str) -> None:
        fn = self.batch_token.functions.offer(token_id, Web3.to_checksum_address(to))
        self._transact(actor, fn)

    def cancel_offer(self, actor: str, token_id: int) -> None:
        self._transact(actor, self.batch_token.functions.cancelOffer(token_id))

    def accept(self, actor: str, token_id: int) -> None:
        self._transact(actor, self.batch_token.functions.accept(token_id))

    def transform(self, actor, input_ids, outputs: list[Output], doc_hash) -> list[int]:
        fn = self.batch_token.functions.transform(
            list(input_ids), [(o.species, o.volume) for o in outputs], hash_to_bytes(doc_hash)
        )
        receipt = self._transact(actor, fn)
        args = self._event_args(receipt, self.batch_token, "BatchTransformed")[0]
        return [int(i) for i in args["outputIds"]]

    def get_batch(self, token_id: int) -> Batch:
        species, volume, parents, origin_plots, permit_id, status, doc_hash = self._call(
            self.batch_token.functions.getBatch(token_id)
        )
        holder = self._call(self.batch_token.functions.ownerOf(token_id))
        offer = self._call(self.batch_token.functions.pendingOffer(token_id))
        return Batch(
            id=token_id,
            species=species,
            volume=int(volume),
            parents=[int(x) for x in parents],
            origin_plots=[int(x) for x in origin_plots],
            permit_id=int(permit_id),
            status=Status(status),
            doc_hash=bytes_to_hash(doc_hash),
            holder=Web3.to_checksum_address(holder),
            pending_offer=None if int(offer, 16) == 0 else Web3.to_checksum_address(offer),
        )

    def batch_count(self) -> int:
        return int(self._call(self.batch_token.functions.batchCount()))

    def is_eudr_ready(self, token_id: int) -> bool:
        return bool(self._call(self.batch_token.functions.isEudrReady(token_id)))

    def events(self, token_id: int | None = None) -> list[LedgerEvent]:
        logs = self.w3.eth.get_logs(
            {
                "fromBlock": 0,
                "toBlock": "latest",
                "address": [self.registry.address, self.batch_token.address],
            }
        )
        out: list[LedgerEvent] = []
        timestamps: dict[int, int] = {}
        for log in sorted(logs, key=lambda x: (x["blockNumber"], x["logIndex"])):
            if not log["topics"]:
                continue
            event = self._domain_events.get((log["address"].lower(), bytes(log["topics"][0])))
            if event is None:
                continue
            decoded = event().process_log(log)
            args = {k: _event_value(k, v) for k, v in decoded["args"].items()}
            if token_id is not None and not _mentions(args, token_id):
                continue
            block = int(log["blockNumber"])
            if block not in timestamps:
                timestamps[block] = int(self.w3.eth.get_block(block)["timestamp"])
            out.append(
                LedgerEvent(
                    name=decoded["event"],
                    args=args,
                    block=block,
                    timestamp=timestamps[block],
                    tx_hash="0x" + bytes(log["transactionHash"]).hex(),
                    log_index=int(log["logIndex"]),
                )
            )
        return out

    @functools.cached_property
    def _domain_events(self) -> dict[tuple[str, bytes], Any]:
        # (address, topic0) -> event
        out = {}
        for contract in (self.registry, self.batch_token):
            for entry in contract.abi:
                if entry.get("type") == "event" and entry["name"] in DOMAIN_EVENTS:
                    types = ",".join(_canonical_type(i) for i in entry["inputs"])
                    topic = bytes(Web3.keccak(text=f"{entry['name']}({types})"))
                    out[(contract.address.lower(), topic)] = getattr(contract.events, entry["name"])
        return out


DOMAIN_EVENTS = frozenset(
    {
        "ParticipantRegistered",
        "PlotRegistered",
        "CheckRecorded",
        "PermitRecorded",
        "BatchMinted",
        "TransferOffered",
        "OfferCancelled",
        "TransferAccepted",
        "BatchTransformed",
    }
)


def _event_value(name: str, value: Any) -> Any:
    if name == "role":
        return ROLE_BY_ID[bytes(value)].value
    if isinstance(value, bytes):
        return bytes_to_hash(value)
    if isinstance(value, (list, tuple)):
        return [int(v) for v in value]
    return value


def _mentions(args: dict[str, Any], token_id: int) -> bool:
    return (
        args.get("tokenId") == token_id
        or token_id in args.get("inputIds", ())
        or token_id in args.get("outputIds", ())
    )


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
