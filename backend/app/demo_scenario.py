"""The full demo story (AGENTS.md "Example scenario") plus two negative cases, via LedgerService.

Positive: plots A–D, permits P-0815 / P-0932, logs L-17 + L-22 move harvester -> haulier ->
sawmill (offer + accept), are sawn into S-45, split into E-1 / E-2 and transferred to the
exporter. E-1 and E-2 are EUDR-ready.

Negative 1 (SC3): plot F fails the satellite check, so the harvester cannot mint a batch from it.
Negative 2: plot G passes, its timber is sawn and exported, then newer imagery shows tree-cover
loss — the batch silently stops being EUDR-ready and the trace says why.

Runs on both ledgers: `python scripts/demo_scenario.py` (LEDGER=fake|chain) or from dev.py.
"""

from __future__ import annotations

from app import accounts
from app.dev_seed import delivery_note, register_demo_plot, seed
from app.documents import DocumentStore, default_store
from app.ledger.base import LITRES_PER_M3, LedgerError, LedgerService, Output
from app.oracles import permit_registry, satellite

M3 = LITRES_PER_M3


def hand_over(ledger: LedgerService, token_id: int, sender: str, receiver: str) -> None:
    ledger.offer(sender, token_id, accounts.address_of(receiver))
    ledger.accept(receiver, token_id)


def run(ledger: LedgerService, docs: DocumentStore | None = None) -> dict:
    """Returns names -> ids; `rejected` holds the error code of the blocked mint (negative 1)."""
    docs = docs or default_store()
    ids = seed(ledger, docs)

    # --- positive story -------------------------------------------------------------------
    for tid in (ids["L-17"], ids["L-22"]):
        hand_over(ledger, tid, "harvester", "haulier")
        hand_over(ledger, tid, "haulier", "sawmill")
    ids["S-45"] = ledger.transform(
        "sawmill",
        [ids["L-17"], ids["L-22"]],
        [Output("sawn boards", 33 * M3)],
        docs.put_json(
            {"type": "sawing_report", "output": "S-45", "inputs": ["L-17", "L-22"], "yield_m3": 33},
            "sawing-report-S-45.json",
        ),
    )[0]
    ids["E-1"], ids["E-2"] = ledger.transform(
        "sawmill",
        [ids["S-45"]],
        [Output("sawn boards", 20 * M3), Output("sawn boards", 13 * M3)],
        docs.put_json(
            {"type": "split_report", "input": "S-45", "outputs": ["E-1", "E-2"]}, "split-S-45.json"
        ),
    )
    for key in ("E-1", "E-2"):
        hand_over(ledger, ids[key], "sawmill", "exporter")

    # --- negative 1: plot fails the satellite check -> cannot mint --------------------------
    ids["Plot F (FAIL)"] = register_demo_plot(ledger, docs, "Plot F (FAIL)", 25.60, 57.10)
    ids["P-1044"] = permit_registry.import_permit(ledger, docs, "P-1044")
    try:
        ledger.mint_from_permit(
            "harvester", ids["P-1044"], [ids["Plot F (FAIL)"]], [8 * M3], "spruce logs",
            docs.put_json(delivery_note("L-90", "spruce", {"Plot F (FAIL)": 8}), "L-90.json"),
        )  # fmt: skip
        ids["rejected"] = ""  # pragma: no cover — would mean SC3 is broken
    except LedgerError as e:
        ids["rejected"] = e.code  # PlotNotCompliant

    # --- negative 2: ready, then newer imagery shows deforestation --------------------------
    ids["Plot G"] = register_demo_plot(ledger, docs, "Plot G", 25.70, 57.30)
    ids["P-1107"] = permit_registry.import_permit(ledger, docs, "P-1107")
    ids["L-31"] = ledger.mint_from_permit(
        "harvester", ids["P-1107"], [ids["Plot G"]], [12 * M3], "birch logs",
        docs.put_json(delivery_note("L-31", "birch", {"Plot G": 12}), "L-31.json"),
    )  # fmt: skip
    hand_over(ledger, ids["L-31"], "harvester", "sawmill")
    ids["S-60"] = ledger.transform(
        "sawmill", [ids["L-31"]], [Output("sawn boards", 11 * M3)],
        docs.put_json({"type": "sawing_report", "output": "S-60", "inputs": ["L-31"]}, "S-60.json"),
    )[0]  # fmt: skip
    hand_over(ledger, ids["S-60"], "sawmill", "exporter")
    satellite.check_plot(ledger, docs, ids["Plot G"], {"deforested_after_2020": True})
    return ids


def describe(ledger: LedgerService, ids: dict) -> str:
    lines = [f"{k}: {v}" for k, v in ids.items()]
    lines.append("")
    for name in ("E-1", "E-2", "S-60"):
        lines.append(f"{name} (batch #{ids[name]}) EUDR-ready: {ledger.is_eudr_ready(ids[name])}")
    lines.append(f"Mint from failing plot F rejected with: {ids['rejected']}")
    return "\n".join(lines)


def main() -> None:
    from app.config import get_settings
    from app.ledger import create_ledger

    ledger = create_ledger(get_settings())
    print(describe(ledger, run(ledger)))


if __name__ == "__main__":
    main()
