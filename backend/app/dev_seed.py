"""Minimal development data so the UI has something to show from day 1.

Loads plots A–D (registered, checked, permitted) and the two log batches L-17 and L-22 held by the
harvester — the start of the example in AGENTS.md. WP4's scripts/demo_scenario.py extends this into
the full story (transport, sawing, split, export, a failing plot).

Run against a chain: `LEDGER=chain python -m app.dev_seed` (dev.py does this).
"""

from __future__ import annotations

from app import accounts
from app.hashing import sha256_json
from app.ledger.base import LITRES_PER_M3, LedgerService
from app.oracles import permit_registry, satellite

YEAR = 365 * 24 * 3600


def demo_plot_geojson(label: str, lon: float, lat: float) -> dict:
    d = 0.004
    ring = [[lon, lat], [lon + d, lat], [lon + d, lat + d], [lon, lat + d], [lon, lat]]
    return {
        "type": "Feature",
        "properties": {"label": label},
        "geometry": {"type": "Polygon", "coordinates": [ring]},
    }


DEMO_PLOTS = {  # label -> (lon, lat), somewhere in Vidzeme
    "Plot A": (25.30, 57.20),
    "Plot B": (25.31, 57.20),
    "Plot C": (25.40, 57.25),
    "Plot D": (25.41, 57.25),
}


def seed(ledger: LedgerService) -> dict[str, int]:
    """Returns name -> id for what it created."""
    ids: dict[str, int] = {}
    for label, (lon, lat) in DEMO_PLOTS.items():
        gj = demo_plot_geojson(label, lon, lat)
        pid = ledger.register_plot("forest_owner", sha256_json(gj), label)
        res = satellite.check(label, gj)
        ledger.record_check("oracle", pid, res.passed, sha256_json({"plot": label, **res.__dict__}))
        ids[label] = pid
    harvester = accounts.address_of("harvester")
    for number in ("P-0815", "P-0932"):
        rec = permit_registry.lookup(number)
        assert rec is not None
        ids[number] = ledger.record_permit(
            "oracle",
            harvester,
            [ids[label] for label in rec.planned_volumes],
            list(rec.planned_volumes.values()),
            ledger.now() + rec.valid_days * 24 * 3600,
            sha256_json({"permit": number}),
        )
    # One truckload each: the delivery note states how much came from each plot.
    m3 = LITRES_PER_M3
    ids["L-17"] = ledger.mint_from_permit(
        "harvester",
        ids["P-0815"],
        [ids["Plot A"], ids["Plot B"]],
        [17 * m3, 13 * m3],
        "spruce logs",
        sha256_json({"delivery_note": "L-17"}),
    )
    ids["L-22"] = ledger.mint_from_permit(
        "harvester",
        ids["P-0932"],
        [ids["Plot C"], ids["Plot D"]],
        [16 * m3, 14 * m3],
        "pine logs",
        sha256_json({"delivery_note": "L-22"}),
    )
    return ids


if __name__ == "__main__":
    from app.config import get_settings
    from app.ledger import create_ledger

    print(seed(create_ledger(get_settings())))
