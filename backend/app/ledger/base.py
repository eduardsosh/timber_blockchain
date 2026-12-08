"""LedgerService: the Python mirror of docs/contract-spec.md (ADR-0006).

Everything in the backend talks to the ledger only through this interface. Implementations:
- FakeLedger  (app/ledger/fake.py)  in-memory, same rules, no blockchain needed
- ChainLedger (app/ledger/chain.py) web3.py against the deployed contracts

Conventions
- `actor` is a demo-account key from app/accounts.py ("harvester", "sawmill", ...). The ledger
  acts as that account (ChainLedger signs with its key; FakeLedger uses it as msg.sender).
- Addresses are checksummed hex strings. Hashes are "0x" + 64 hex chars (SHA-256).
- Volumes are integer litres (1 m³ = 1000). Times are Unix seconds (chain time, see `now()`).
- Rule violations raise LedgerError whose `code` is the Solidity custom-error name.
"""

from __future__ import annotations

import enum
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

ZERO_HASH = "0x" + "00" * 32
ZERO_ADDRESS = "0x" + "00" * 20
LITRES_PER_M3 = 1000


class Role(str, enum.Enum):
    """Business roles. On-chain id is keccak256(name), see contracts/interfaces/Roles.sol."""

    FOREST_OWNER = "FOREST_OWNER"
    HARVESTER = "HARVESTER"
    HAULIER = "HAULIER"
    SAWMILL = "SAWMILL"
    EXPORTER = "EXPORTER"
    AUDITOR = "AUDITOR"
    ORACLE = "ORACLE"


class Status(enum.IntEnum):
    ACTIVE = 0
    RETIRED = 1


class LedgerError(Exception):
    """A business-rule violation. `code` = Solidity custom-error name, e.g. "InvalidVolume"."""

    def __init__(self, code: str, message: str = "", **details: Any):
        self.code = code
        self.details = details
        super().__init__(f"{code}: {message}" if message else code)


@dataclass(frozen=True)
class Participant:
    address: str
    name: str
    role: Role


@dataclass(frozen=True)
class Plot:
    id: int
    owner: str
    geo_hash: str
    label: str
    check_done: bool
    check_passed: bool
    checked_at: int
    evidence_hash: str


@dataclass(frozen=True)
class Permit:
    """A State Forest Service felling permit covering one or more plots (felling sites).
    planned_volumes[i] / used_volumes[i] belong to plot_ids[i] (ADR-0009)."""

    id: int
    harvester: str
    plot_ids: list[int]
    planned_volumes: list[int]
    used_volumes: list[int]
    valid_until: int
    doc_hash: str

    def _index(self, plot_id: int) -> int:
        try:
            return self.plot_ids.index(plot_id)
        except ValueError:
            raise LedgerError("PlotNotInPermit", permitId=self.id, plotId=plot_id) from None

    def planned(self, plot_id: int) -> int:
        return self.planned_volumes[self._index(plot_id)]

    def remaining(self, plot_id: int) -> int:
        i = self._index(plot_id)
        return self.planned_volumes[i] - self.used_volumes[i]

    @property
    def total_planned(self) -> int:
        return sum(self.planned_volumes)

    @property
    def total_used(self) -> int:
        return sum(self.used_volumes)


@dataclass(frozen=True)
class Batch:
    id: int
    species: str
    volume: int
    parents: list[int]
    origin_plots: list[int]
    permit_id: int  # 0 unless minted from a permit
    status: Status
    doc_hash: str
    holder: str  # ownerOf(tokenId)
    pending_offer: str | None  # recipient address, or None

    @property
    def active(self) -> bool:
        return self.status == Status.ACTIVE


@dataclass(frozen=True)
class Output:
    species: str
    volume: int


@dataclass(frozen=True)
class LedgerEvent:
    """A domain event (names/args exactly as the Solidity events; ERC-721/AccessControl events
    such as Transfer or RoleGranted are not included)."""

    name: str
    args: dict[str, Any]
    block: int
    timestamp: int
    tx_hash: str | None = None
    log_index: int = 0
    extra: dict[str, Any] = field(default_factory=dict)


class LedgerService(ABC):
    # ------------------------------------------------------------------ registry: writes
    @abstractmethod
    def register_participant(self, actor: str, account: str, role: Role, name: str) -> None:
        """Admin only. AlreadyRegistered."""

    @abstractmethod
    def register_plot(self, actor: str, geo_hash: str, label: str) -> int:
        """FOREST_OWNER only. MissingGeolocation. Returns plot id."""

    @abstractmethod
    def record_check(self, actor: str, plot_id: int, passed: bool, evidence_hash: str) -> None:
        """ORACLE only. UnknownPlot. Overwrites a previous result."""

    @abstractmethod
    def record_permit(
        self,
        actor: str,
        harvester: str,
        plot_ids: list[int],
        planned_volumes: list[int],
        valid_until: int,
        doc_hash: str,
    ) -> int:
        """ORACLE only. Returns permit id. NotHarvester, EmptyPlotList, LengthMismatch,
        UnknownPlot, DuplicatePlot, InvalidVolume, PlotAlreadyPermitted."""

    # ------------------------------------------------------------------ registry: reads
    @abstractmethod
    def participant(self, address: str) -> Participant | None: ...

    @abstractmethod
    def participants(self) -> list[Participant]:
        """All registered participants (from ParticipantRegistered events on chain)."""

    @abstractmethod
    def get_plot(self, plot_id: int) -> Plot:
        """UnknownPlot."""

    @abstractmethod
    def plot_count(self) -> int: ...

    @abstractmethod
    def get_permit(self, permit_id: int) -> Permit:
        """UnknownPermit."""

    @abstractmethod
    def permit_count(self) -> int: ...

    @abstractmethod
    def permit_covers_plot(self, permit_id: int, plot_id: int) -> bool: ...

    @abstractmethod
    def latest_permit_of(self, plot_id: int) -> int:
        """Most recent permit id recorded for the plot, 0 if none."""

    @abstractmethod
    def is_permit_valid(self, permit_id: int) -> bool: ...

    @abstractmethod
    def is_plot_compliant(self, plot_id: int) -> bool: ...

    # ------------------------------------------------------------------ batches: writes
    @abstractmethod
    def mint_from_permit(
        self,
        actor: str,
        permit_id: int,
        plot_ids: list[int],
        volumes: list[int],
        species: str,
        doc_hash: str,
    ) -> int:
        """HARVESTER only. volumes[i] litres come from plot_ids[i]. Returns token id.
        See contract-spec.md for the rules."""

    @abstractmethod
    def offer(self, actor: str, token_id: int, to: str) -> None: ...

    @abstractmethod
    def cancel_offer(self, actor: str, token_id: int) -> None: ...

    @abstractmethod
    def accept(self, actor: str, token_id: int) -> None: ...

    @abstractmethod
    def transform(
        self, actor: str, input_ids: list[int], outputs: list[Output], doc_hash: str
    ) -> list[int]:
        """SAWMILL only. Returns output token ids."""

    # ------------------------------------------------------------------ batches: reads
    @abstractmethod
    def get_batch(self, token_id: int) -> Batch:
        """UnknownBatch."""

    @abstractmethod
    def batch_count(self) -> int: ...

    @abstractmethod
    def is_eudr_ready(self, token_id: int) -> bool: ...

    # ------------------------------------------------------------------ history / time
    @abstractmethod
    def events(self, token_id: int | None = None) -> list[LedgerEvent]:
        """Domain events in chain order. With token_id: only events mentioning that token
        (tokenId, or inputIds/outputIds of BatchTransformed)."""

    @abstractmethod
    def now(self) -> int:
        """Current chain time (latest block timestamp)."""

    @abstractmethod
    def advance_time(self, seconds: int) -> None:
        """Dev/test only: move chain time forward (e.g. to expire a permit)."""

    # ------------------------------------------------------------------ convenience (concrete)
    def list_plots(self) -> list[Plot]:
        return [self.get_plot(i) for i in range(1, self.plot_count() + 1)]

    def list_permits(self) -> list[Permit]:
        return [self.get_permit(i) for i in range(1, self.permit_count() + 1)]

    def list_batches(self) -> list[Batch]:
        return [self.get_batch(i) for i in range(1, self.batch_count() + 1)]

    def batches_held_by(self, address: str) -> list[Batch]:
        a = address.lower()
        return [b for b in self.list_batches() if b.holder.lower() == a]

    def offers_to(self, address: str) -> list[Batch]:
        a = address.lower()
        return [b for b in self.list_batches() if b.pending_offer and b.pending_offer.lower() == a]
