"""Mock satellite deforestation check against the 31 Dec 2020 cut-off.

MOCK — real world: e.g. Global Forest Watch / Sentinel-2 tree-cover-loss data for the plot polygon.
Here: deterministic. A plot whose label contains "FAIL" or whose GeoJSON has
properties.deforested_after_2020 == true fails; everything else passes. The result is wrapped in an
evidence report (JSON) stored off-chain; its hash goes on-chain with the result (EUDR Art. 9(1)(g)).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.documents import DocumentStore
from app.ledger.base import LedgerService

CUTOFF = "2020-12-31"
PROVIDER = "Satellite tree-cover analysis (MOCK oracle)"


@dataclass(frozen=True)
class CheckResult:
    passed: bool
    reason: str


def check(label: str, geojson: dict[str, Any] | None = None) -> CheckResult:
    props = (geojson or {}).get("properties") or {}
    if "FAIL" in label.upper() or props.get("deforested_after_2020"):
        return CheckResult(False, "tree-cover loss detected after 2020-12-31")
    return CheckResult(True, "no tree-cover loss after 2020-12-31")


def evidence_report(
    plot_id: int, label: str, geo_hash: str, result: CheckResult, checked_at: int
) -> dict:
    return {
        "type": "deforestation_check_report",
        "provider": PROVIDER,
        "cutoff_date": CUTOFF,
        "regulation": "EUDR Art. 2(13), 3(a)",
        "plot_id": plot_id,
        "plot_label": label,
        "geometry_hash": geo_hash,
        "imagery": "Sentinel-2 (simulated)",
        "result": "PASS" if result.passed else "FAIL",
        "finding": result.reason,
        "checked_at": checked_at,
    }


def check_plot(
    ledger: LedgerService,
    docs: DocumentStore,
    plot_id: int,
    extra_properties: dict[str, Any] | None = None,
) -> CheckResult:
    """Oracle action: run the check for a registered plot, store the evidence report and record
    result + report hash on-chain. A repeated call overwrites the previous result. With
    `extra_properties` (e.g. {"deforested_after_2020": True}) the analysis is run on the plot's
    GeoJSON with those properties merged in — simulates newer imagery for the demo."""
    plot = ledger.get_plot(plot_id)
    geojson = docs.get_json(plot.geo_hash)  # None if the geometry file is not available
    if extra_properties:
        geojson = {
            **(geojson or {}),
            "properties": {**((geojson or {}).get("properties") or {}), **extra_properties},
        }
    result = check(plot.label, geojson)
    report = evidence_report(plot_id, plot.label, plot.geo_hash, result, ledger.now())
    ledger.record_check(
        "oracle", plot_id, result.passed, docs.put_json(report, f"check-{plot_id}.json")
    )
    return result
