"""In-memory LedgerService that enforces the same rules as the contracts (ADR-0006).

This is the executable version of docs/contract-spec.md. If you change a rule here, change the
spec and the Solidity code too — tests/test_ledger_contract.py runs against both implementations.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field, replace
from typing import Any

from app import accounts
from app.ledger.base import (
    ZERO_HASH,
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

ADMIN = "DEFAULT_ADMIN_ROLE"


@dataclass
class _Batch:
    species: str
    volume: int
    parents: list[int]
    origin_plots: list[int]
    permit_id: int
    status: Status
    doc_hash: str
    holder: str
    offer: str | None = None


@dataclass
class _State:
    participants: dict[str, Participant] = field(default_factory=dict)  # lower(address) -> P
    plots: list[Plot] = field(default_factory=list)
    permits: list[Permit] = field(default_factory=list)
    batches: list[_Batch] = field(default_factory=list)
    events: list[LedgerEvent] = field(default_factory=list)


class FakeLedger(LedgerService):
    def __init__(self, register_demo_participants: bool = True):
        self._s = _State()
        self._time_offset = 0
        self._block = 0
        self._admin = accounts.address_of("admin").lower()
        self._latest_permit: dict[int, int] = {}  # plot id -> most recent permit id
        if register_demo_participants:
            # Mirrors contracts/scripts/deploy.ts.
            for acc in accounts.registered_at_deploy():
                self.register_participant("admin", acc.address, acc.role, acc.name)

    # ------------------------------------------------------------------ helpers
    def _sender(self, actor: str) -> str:
        return accounts.address_of(actor)

    def _require_role(self, actor: str, role: Role | str) -> str:
        sender = self._sender(actor)
        if role == ADMIN:
            ok = sender.lower() == self._admin
        else:
            p = self._s.participants.get(sender.lower())
            ok = p is not None and p.role == role
        if not ok:
            raise LedgerError(
                "AccessControlUnauthorizedAccount",
                f"{actor} lacks role {getattr(role, 'value', role)}",
                account=sender,
                role=role,
            )
        return sender

    def _emit(self, event_name: str, /, **args: Any) -> None:
        self._block += 1
        self._s.events.append(
            LedgerEvent(name=event_name, args=args, block=self._block, timestamp=self.now())
        )

    def _plot(self, plot_id: int) -> Plot:
        if not 1 <= plot_id <= len(self._s.plots):
            raise LedgerError("UnknownPlot", f"plot {plot_id}", plotId=plot_id)
        return self._s.plots[plot_id - 1]

    def _permit(self, permit_id: int) -> Permit:
        if not 1 <= permit_id <= len(self._s.permits):
            raise LedgerError("UnknownPermit", f"permit {permit_id}", permitId=permit_id)
        return self._s.permits[permit_id - 1]

    def _batch(self, token_id: int) -> _Batch:
        if not 1 <= token_id <= len(self._s.batches):
            raise LedgerError("UnknownBatch", f"batch {token_id}", tokenId=token_id)
        return self._s.batches[token_id - 1]

    def _require_holder(self, actor: str, token_id: int) -> tuple[str, _Batch]:
        sender = self._sender(actor)
        b = self._batch(token_id)
        if b.holder.lower() != sender.lower():
            raise LedgerError(
                "NotHolder",
                f"{actor} does not hold batch {token_id}",
                tokenId=token_id,
                account=sender,
            )
        return sender, b

    # ------------------------------------------------------------------ registry: writes
    def register_participant(self, actor: str, account: str, role: Role, name: str) -> None:
        self._require_role(actor, ADMIN)
        if account.lower() in self._s.participants:
            raise LedgerError("AlreadyRegistered", account, account=account)
        self._s.participants[account.lower()] = Participant(account, name, Role(role))
        self._emit("ParticipantRegistered", account=account, role=Role(role).value, name=name)

    def register_plot(self, actor: str, geo_hash: str, label: str) -> int:
        owner = self._require_role(actor, Role.FOREST_OWNER)
        if not geo_hash or int(geo_hash, 16) == 0:
            raise LedgerError("MissingGeolocation", "plot needs a geolocation hash")
        plot_id = len(self._s.plots) + 1
        self._s.plots.append(Plot(plot_id, owner, geo_hash, label, False, False, 0, ZERO_HASH))
        self._emit("PlotRegistered", plotId=plot_id, owner=owner, geoHash=geo_hash, label=label)
        return plot_id

    def record_check(self, actor: str, plot_id: int, passed: bool, evidence_hash: str) -> None:
        self._require_role(actor, Role.ORACLE)
        plot = self._plot(plot_id)
        self._s.plots[plot_id - 1] = replace(
            plot,
            check_done=True,
            check_passed=passed,
            checked_at=self.now(),
            evidence_hash=evidence_hash,
        )
        self._emit("CheckRecorded", plotId=plot_id, passed=passed, evidenceHash=evidence_hash)

    def record_permit(
        self, actor, harvester, plot_ids, planned_volumes, valid_until, doc_hash
    ) -> int:
        self._require_role(actor, Role.ORACLE)
        p = self._s.participants.get(harvester.lower())
        if p is None or p.role != Role.HARVESTER:
            raise LedgerError("NotHarvester", harvester, account=harvester)
        if not plot_ids:
            raise LedgerError("EmptyPlotList")
        if len(plot_ids) != len(planned_volumes):
            raise LedgerError("LengthMismatch")
        _require_distinct(plot_ids)
        for pid in plot_ids:
            self._plot(pid)
        if any(v <= 0 for v in planned_volumes):
            raise LedgerError("InvalidVolume")
        for pid in plot_ids:
            latest = self.latest_permit_of(pid)
            if latest and self.is_permit_valid(latest):
                raise LedgerError(
                    "PlotAlreadyPermitted", f"plot {pid}", plotId=pid, permitId=latest
                )
        permit_id = len(self._s.permits) + 1
        self._s.permits.append(
            Permit(
                permit_id,
                harvester,
                list(plot_ids),
                list(planned_volumes),
                [0] * len(plot_ids),
                valid_until,
                doc_hash,
            )
        )
        for pid in plot_ids:
            self._latest_permit[pid] = permit_id
        self._emit(
            "PermitRecorded",
            permitId=permit_id,
            harvester=harvester,
            plotIds=list(plot_ids),
            plannedVolumes=list(planned_volumes),
            validUntil=valid_until,
        )
        return permit_id

    # ------------------------------------------------------------------ registry: reads
    def participant(self, address: str) -> Participant | None:
        return self._s.participants.get(address.lower())

    def participants(self) -> list[Participant]:
        return list(self._s.participants.values())

    def get_plot(self, plot_id: int) -> Plot:
        return self._plot(plot_id)

    def plot_count(self) -> int:
        return len(self._s.plots)

    def get_permit(self, permit_id: int) -> Permit:
        return self._permit(permit_id)

    def permit_count(self) -> int:
        return len(self._s.permits)

    def permit_covers_plot(self, permit_id: int, plot_id: int) -> bool:
        return plot_id in self._permit(permit_id).plot_ids

    def latest_permit_of(self, plot_id: int) -> int:
        return self._latest_permit.get(plot_id, 0)

    def is_permit_valid(self, permit_id: int) -> bool:
        if not 1 <= permit_id <= len(self._s.permits):
            return False
        return self.now() <= self._s.permits[permit_id - 1].valid_until

    def is_plot_compliant(self, plot_id: int) -> bool:
        plot = self._plot(plot_id)
        has_permit = self.latest_permit_of(plot_id) != 0  # ADR-0010: not "still valid"
        return int(plot.geo_hash, 16) != 0 and plot.check_done and plot.check_passed and has_permit

    # ------------------------------------------------------------------ batches: writes
    def mint_from_permit(self, actor, permit_id, plot_ids, volumes, species, doc_hash) -> int:
        sender = self._require_role(actor, Role.HARVESTER)
        if not plot_ids:
            raise LedgerError("EmptyPlotList")
        if len(plot_ids) != len(volumes):
            raise LedgerError("LengthMismatch")
        if any(v <= 0 for v in volumes):
            raise LedgerError("InvalidVolume")
        permit = self._permit(permit_id)
        if permit.harvester.lower() != sender.lower():
            raise LedgerError(
                "NotPermitHolder", f"permit {permit_id}", permitId=permit_id, account=sender
            )
        if not self.is_permit_valid(permit_id):
            raise LedgerError("PermitInvalid", f"permit {permit_id} expired", permitId=permit_id)
        _require_distinct(plot_ids)
        for pid in plot_ids:
            if pid not in permit.plot_ids:
                raise LedgerError("PlotNotInPermit", f"plot {pid}", permitId=permit_id, plotId=pid)
            if not self.is_plot_compliant(pid):
                raise LedgerError("PlotNotCompliant", f"plot {pid}", plotId=pid)
        used = list(permit.used_volumes)
        for pid, vol in zip(plot_ids, volumes, strict=True):  # registry.consumePermitVolume
            i = permit.plot_ids.index(pid)
            remaining = permit.planned_volumes[i] - used[i]
            if vol > remaining:
                raise LedgerError(
                    "PermitVolumeExceeded",
                    f"plot {pid}: {vol} > {remaining}",
                    permitId=permit_id,
                    plotId=pid,
                    requested=vol,
                    remaining=remaining,
                )
            used[i] += vol
        self._s.permits[permit_id - 1] = replace(permit, used_volumes=used)
        token_id = len(self._s.batches) + 1
        volume = sum(volumes)
        self._s.batches.append(
            _Batch(species, volume, [], list(plot_ids), permit_id, Status.ACTIVE, doc_hash, sender)
        )
        self._emit(
            "BatchMinted", tokenId=token_id, permitId=permit_id, holder=sender, volume=volume
        )
        return token_id

    def offer(self, actor: str, token_id: int, to: str) -> None:
        sender, b = self._require_holder(actor, token_id)
        if b.status != Status.ACTIVE:
            raise LedgerError("BatchRetired", f"batch {token_id}", tokenId=token_id)
        if to.lower() == sender.lower():
            raise LedgerError("SelfOffer")
        if to.lower() not in self._s.participants:
            raise LedgerError("UnknownParticipant", to, account=to)
        b.offer = to
        self._emit("TransferOffered", tokenId=token_id, **{"from": sender}, to=to)

    def cancel_offer(self, actor: str, token_id: int) -> None:
        _, b = self._require_holder(actor, token_id)
        if b.offer is None:
            raise LedgerError("NoOffer", f"batch {token_id}", tokenId=token_id)
        b.offer = None
        self._emit("OfferCancelled", tokenId=token_id)

    def accept(self, actor: str, token_id: int) -> None:
        sender = self._sender(actor)
        b = self._batch(token_id)
        if b.offer is None:
            raise LedgerError("NoOffer", f"batch {token_id}", tokenId=token_id)
        if b.offer.lower() != sender.lower():
            raise LedgerError(
                "NotOfferRecipient", f"batch {token_id}", tokenId=token_id, account=sender
            )
        previous = b.holder
        b.holder, b.offer = sender, None
        self._emit("TransferAccepted", tokenId=token_id, **{"from": previous}, to=sender)

    def transform(self, actor, input_ids, outputs: list[Output], doc_hash) -> list[int]:
        sender = self._require_role(actor, Role.SAWMILL)
        if not input_ids:
            raise LedgerError("EmptyInputs")
        if not outputs:
            raise LedgerError("EmptyOutputs")
        seen: set[int] = set()
        volume_in = 0
        origin: list[int] = []
        for tid in input_ids:
            if tid in seen:
                raise LedgerError("DuplicateInput", f"batch {tid}", tokenId=tid)
            seen.add(tid)
            _, b = self._require_holder(actor, tid)
            if b.status != Status.ACTIVE:
                raise LedgerError("BatchRetired", f"batch {tid}", tokenId=tid)
            volume_in += b.volume
            origin.extend(p for p in b.origin_plots if p not in origin)
        if any(o.volume <= 0 for o in outputs):
            raise LedgerError("InvalidVolume")
        volume_out = sum(o.volume for o in outputs)
        if volume_out > volume_in:
            raise LedgerError(
                "VolumeNotConserved",
                f"{volume_out} > {volume_in}",
                inputVolume=volume_in,
                outputVolume=volume_out,
            )
        for tid in input_ids:
            b = self._batch(tid)
            b.status, b.offer = Status.RETIRED, None
        out_ids = []
        for o in outputs:
            self._s.batches.append(
                _Batch(
                    o.species,
                    o.volume,
                    list(input_ids),
                    list(origin),
                    0,
                    Status.ACTIVE,
                    doc_hash,
                    sender,
                )
            )
            out_ids.append(len(self._s.batches))
        self._emit(
            "BatchTransformed",
            inputIds=list(input_ids),
            outputIds=out_ids,
            processor=sender,
            docHash=doc_hash,
        )
        return out_ids

    # ------------------------------------------------------------------ batches: reads
    def get_batch(self, token_id: int) -> Batch:
        b = self._batch(token_id)
        return Batch(
            token_id,
            b.species,
            b.volume,
            list(b.parents),
            list(b.origin_plots),
            b.permit_id,
            b.status,
            b.doc_hash,
            b.holder,
            b.offer,
        )

    def batch_count(self) -> int:
        return len(self._s.batches)

    def is_eudr_ready(self, token_id: int) -> bool:
        b = self._batch(token_id)
        return b.status == Status.ACTIVE and all(self.is_plot_compliant(p) for p in b.origin_plots)

    # ------------------------------------------------------------------ history / time
    def events(self, token_id: int | None = None) -> list[LedgerEvent]:
        if token_id is None:
            return list(self._s.events)
        return [e for e in self._s.events if _mentions(e, token_id)]

    def now(self) -> int:
        return int(time.time()) + self._time_offset

    def advance_time(self, seconds: int) -> None:
        self._time_offset += seconds


def _require_distinct(plot_ids: list[int]) -> None:
    seen: set[int] = set()
    for pid in plot_ids:
        if pid in seen:
            raise LedgerError("DuplicatePlot", f"plot {pid}", plotId=pid)
        seen.add(pid)


def _mentions(e: LedgerEvent, token_id: int) -> bool:
    a = e.args
    return (
        a.get("tokenId") == token_id
        or token_id in a.get("inputIds", ())
        or token_id in a.get("outputIds", ())
    )
