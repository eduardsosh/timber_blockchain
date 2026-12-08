"""Mock satellite deforestation check against the 31 Dec 2020 cut-off.  (stub — WP4 completes)

Real world: e.g. Global Forest Watch / Sentinel-2 tree-cover-loss data for the plot polygon.
Here: deterministic. A plot whose label contains "FAIL" or whose GeoJSON has
properties.deforested_after_2020 == true fails; everything else passes.
WP4: produce an evidence report (JSON) whose hash goes on-chain with the result.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CheckResult:
    passed: bool
    reason: str


def check(label: str, geojson: dict[str, Any] | None = None) -> CheckResult:
    props = (geojson or {}).get("properties") or {}
    if "FAIL" in label.upper() or props.get("deforested_after_2020"):
        return CheckResult(False, "tree-cover loss detected after 2020-12-31")
    return CheckResult(True, "no tree-cover loss after 2020-12-31")
