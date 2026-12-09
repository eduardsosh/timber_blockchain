"""Minimal development data so the UI has something to show from day 1.

Loads plots A–D (registered, checked, permitted) and the two log batches L-17 and L-22 held by the
harvester — the start of the example in AGENTS.md. WP4's scripts/demo_scenario.py extends this into
the full story (transport, sawing, split, export, a failing plot).

Run against a chain: `LEDGER=chain python -m app.dev_seed` (dev.py does this).
"""

from __future__ import annotations

from app import accounts
from app.documents import DocumentStore, default_store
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


def seed(ledger: LedgerService, docs: DocumentStore | None = None) -> dict[str, int]:
    """Returns name -> id for what it created. Off-chain documents go into `docs`
    (default: the store under DATA_DIR, shared with the web app)."""
    docs = docs or default_store()
    ids: dict[str, int] = {}
    for label, (lon, lat) in DEMO_PLOTS.items():
        ids[label] = register_demo_plot(ledger, docs, label, lon, lat)
    for number in ("P-0815", "P-0932"):
        ids[number] = permit_registry.import_permit(ledger, docs, number)
    # One truckload each: the delivery note states how much came from each plot.
    m3 = LITRES_PER_M3
    ids["L-17"] = ledger.mint_from_permit(
        "harvester",
        ids["P-0815"],
        [ids["Plot A"], ids["Plot B"]],
        [17 * m3, 13 * m3],
        "spruce logs",
        docs.put_json(delivery_note("L-17", "spruce", {"Plot A": 17, "Plot B": 13}), "L-17.json"),
    )
    ids["L-22"] = ledger.mint_from_permit(
        "harvester",
        ids["P-0932"],
        [ids["Plot C"], ids["Plot D"]],
        [16 * m3, 14 * m3],
        "pine logs",
        docs.put_json(delivery_note("L-22", "pine", {"Plot C": 16, "Plot D": 14}), "L-22.json"),
    )
    return ids


def register_demo_plot(
    ledger: LedgerService, docs: DocumentStore, label: str, lon: float, lat: float
) -> int:
    """Owner registers a plot (GeoJSON stored off-chain, hash on-chain); the satellite oracle
    then checks it."""
    geojson = demo_plot_geojson(label, lon, lat)
    plot_id = ledger.register_plot(
        "forest_owner", docs.put_json(geojson, f"{label}.geojson"), label
    )
    satellite.check_plot(ledger, docs, plot_id)
    return plot_id


def delivery_note(number: str, species: str, volumes_m3: dict[str, int]) -> dict:
    return {
        "type": "delivery_note",
        "number": number,
        "species": species,
        "volume_m3_per_plot": volumes_m3,
        "issued_by": accounts.account("harvester").name,
    }


if __name__ == "__main__":
    from app.config import get_settings
    from app.ledger import create_ledger

    print(seed(create_ledger(get_settings())))
