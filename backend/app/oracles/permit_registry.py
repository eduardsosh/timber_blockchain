"""Mock State Forest Service felling-permit registry.  (stub — WP4 completes)

Real world: permits come from the State Forest Service (Valsts meža dienests). Here: fixtures.
WP4: richer fixtures, "import permit by number" action used by the harvester UI, a permit document
(JSON or text) whose hash goes on-chain.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PermitRecord:
    number: str  # e.g. "P-0815"
    plot_labels: list[str]  # plots the permit covers (matched to registered plots by label)
    allowed_volume: int  # litres
    valid_days: int  # validity from import time


PERMITS: dict[str, PermitRecord] = {
    "P-0815": PermitRecord("P-0815", ["Plot A", "Plot B"], 35_000, 365),
    "P-0932": PermitRecord("P-0932", ["Plot C", "Plot D"], 34_000, 365),
}


def lookup(number: str) -> PermitRecord | None:
    return PERMITS.get(number)
