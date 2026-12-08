"""Mock State Forest Service felling-permit registry.  (stub — WP4 completes)

Real world: permits come from the State Forest Service (Valsts meža dienests). Here: fixtures.
WP4: richer fixtures, "import permit by number" action used by the harvester UI, a permit document
(JSON or text) whose hash goes on-chain.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PermitRecord:
    """Shape of a Latvian felling permit ("apliecinājums koku ciršanai", MK Nr. 935 p.74) plus the
    planned volume per felling site from the application (p.76.4). See ADR-0009."""

    number: str  # e.g. "P-0815"
    planned_volumes: dict[str, int]  # plot label -> planned felling volume, litres
    valid_days: int  # 3 calendar years for most fellings (p.84.2); shortened in the demo


PERMITS: dict[str, PermitRecord] = {
    "P-0815": PermitRecord("P-0815", {"Plot A": 20_000, "Plot B": 15_000}, 365),
    "P-0932": PermitRecord("P-0932", {"Plot C": 18_000, "Plot D": 16_000}, 365),
}


def lookup(number: str) -> PermitRecord | None:
    return PERMITS.get(number)
