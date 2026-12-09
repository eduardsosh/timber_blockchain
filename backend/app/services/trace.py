"""Provenance trace: batch -> parent batches -> ... -> log batches -> origin plots (BP8).

Pure read-side logic on top of `LedgerService`. For every origin plot it gathers the evidence the
EUDR-ready rule depends on and explains, in words, why a batch is *not* ready. The `reasons` mirror
`isEudrReady` on-chain (a test asserts both agree); `warnings` are off-chain gaps (e.g. the
geometry file is missing) that do not change the on-chain verdict but make the DDS incomplete.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.documents import DocumentStore
from app.ledger.base import ZERO_HASH, Batch, LedgerEvent, LedgerService, Permit, Plot, Status


@dataclass
class DocRef:
    label: str
    hash: str
    status: str  # verified | missing | corrupt


@dataclass
class PlotEvidence:
    plot: Plot
    geojson: dict[str, Any] | None
    geo_status: str  # verified | missing | corrupt
    evidence_report: dict[str, Any] | None
    evidence_status: str
    permit: Permit | None
    permit_doc: dict[str, Any] | None
    permit_status: str
    compliant: bool
    reasons: list[str] = field(default_factory=list)  # on-chain reasons for non-compliance
    warnings: list[str] = field(default_factory=list)  # off-chain evidence gaps


@dataclass
class TraceNode:
    batch: Batch
    events: list[LedgerEvent]
    doc: DocRef
    parents: list[TraceNode] = field(default_factory=list)

    @property
    def is_log(self) -> bool:
        return not self.batch.parents


@dataclass
class Trace:
    root: TraceNode
    nodes: dict[int, TraceNode]  # every batch in the ancestry, incl. the root
    plots: dict[int, PlotEvidence]  # origin plot id -> evidence
    ready: bool
    reasons: list[str]
    warnings: list[str]

    @property
    def log_nodes(self) -> list[TraceNode]:
        return [n for n in self.nodes.values() if n.is_log]


def plot_evidence(ledger: LedgerService, docs: DocumentStore, plot_id: int) -> PlotEvidence:
    plot = ledger.get_plot(plot_id)
    label = f"plot #{plot.id} ({plot.label})"
    reasons: list[str] = []
    warnings: list[str] = []

    if plot.geo_hash == ZERO_HASH:
        reasons.append(f"{label}: no geolocation registered")
    if not plot.check_done:
        reasons.append(f"{label}: no deforestation check recorded yet")
    elif not plot.check_passed:
        reasons.append(f"{label}: deforestation check FAILED (tree-cover loss after 2020-12-31)")
    permit_id = ledger.latest_permit_of(plot_id)
    permit = ledger.get_permit(permit_id) if permit_id else None
    if permit is None:
        reasons.append(f"{label}: no felling permit recorded")

    geojson = docs.get_json(plot.geo_hash)
    geo_status = docs.status(plot.geo_hash)
    if geo_status != "verified":
        warnings.append(
            f"{label}: geometry file {geo_status} — cannot verify against on-chain hash"
        )
    report = docs.get_json(plot.evidence_hash) if plot.check_done else None
    evidence_status = docs.status(plot.evidence_hash) if plot.check_done else "missing"
    if plot.check_done and evidence_status != "verified":
        warnings.append(f"{label}: satellite evidence report {evidence_status}")
    permit_doc = docs.get_json(permit.doc_hash) if permit else None
    permit_status = docs.status(permit.doc_hash) if permit else "missing"
    if permit and permit_status != "verified":
        warnings.append(f"{label}: permit document {permit_status}")

    return PlotEvidence(
        plot, geojson, geo_status, report, evidence_status, permit, permit_doc, permit_status,
        compliant=not reasons, reasons=reasons, warnings=warnings,
    )  # fmt: skip


def trace_batch(ledger: LedgerService, docs: DocumentStore, token_id: int) -> Trace:
    """Raises LedgerError("UnknownBatch") for a bad id."""
    nodes: dict[int, TraceNode] = {}

    def build(tid: int) -> TraceNode:
        if tid in nodes:
            return nodes[tid]
        b = ledger.get_batch(tid)
        node = TraceNode(
            b,
            ledger.events(tid),
            DocRef("delivery note / sawing report", b.doc_hash, docs.status(b.doc_hash)),
        )
        nodes[tid] = node
        node.parents = [build(p) for p in b.parents]
        return node

    root = build(token_id)
    plots = {pid: plot_evidence(ledger, docs, pid) for pid in sorted(root.batch.origin_plots)}

    reasons: list[str] = []
    if root.batch.status == Status.RETIRED:
        reasons.append(
            "batch is retired (consumed by a transformation) — trace its outputs instead"
        )
    for ev in plots.values():
        reasons.extend(ev.reasons)
    warnings = [w for ev in plots.values() for w in ev.warnings]
    ready = ledger.is_eudr_ready(token_id)
    if not ready and not reasons:  # pragma: no cover — would mean trace and contract disagree
        reasons.append("the ledger reports the batch as not EUDR-ready")
    return Trace(root, nodes, plots, ready, reasons, warnings)
