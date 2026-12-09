"""DDS data for a batch (BP9): EUDR Art. 9(1) as mapped in docs/requirements.md §3.

Compiled entirely from the ledger plus the off-chain documents whose hashes are on-chain. This is
*DDS data*, not a filed statement: submitting to the EU information system is out of scope.
"""

from __future__ import annotations

import math
import time
from datetime import datetime, timezone
from typing import Any

from app import accounts
from app.documents import DocumentStore
from app.ledger.base import LITRES_PER_M3, LedgerEvent, LedgerService
from app.services.trace import PlotEvidence, Trace, TraceNode, trace_batch

COUNTRY = "LV"  # prototype constant: all plots are in the Latvian registry

# common name -> (scientific name, wood density kg/m³). Densities are rough Nordic averages for
# air-dried wood, used only to derive net mass from volume (Art. 9(1)(b)) — documented assumption.
SPECIES: dict[str, tuple[str, int]] = {
    "spruce": ("Picea abies", 450),
    "pine": ("Pinus sylvestris", 510),
    "birch": ("Betula pendula", 650),
    "aspen": ("Populus tremula", 450),
    "alder": ("Alnus glutinosa", 530),
    "oak": ("Quercus robur", 700),
}
UNKNOWN_DENSITY = 500

# Contact details are off-chain (ADR-0005); fixtures for the demo companies.
CONTACTS: dict[str, dict[str, str]] = {
    "forest_owner": {"address": "Meža iela 1, Valmiera, LV-4201", "email": "janis@example.lv"},
    "harvester": {"address": "Cirtēju iela 5, Cēsis, LV-4101", "email": "info@mezacirte.example"},
    "haulier": {
        "address": "Transporta iela 12, Rīga, LV-1050",
        "email": "dispecers@kokvedejs.example",
    },
    "sawmill": {
        "address": "Zāģētavas iela 3, Smiltene, LV-4729",
        "email": "ordering@vidzemesawmill.example",
    },
    "exporter": {
        "address": "Ostas iela 20, Liepāja, LV-3401",
        "email": "export@baltictimber.example",
    },
}


def species_key(species_text: str) -> str:
    words = species_text.lower().split()
    return next((w for w in words if w in SPECIES), "unknown")


def hs_code(is_log_batch: bool) -> dict[str, str]:
    if is_log_batch:
        return {"code": "4403", "description": "Wood in the rough (roundwood)"}
    return {"code": "4407", "description": "Wood sawn or chipped lengthwise"}


def composition(
    node: TraceNode, _cache: dict[int, dict[str, float]] | None = None
) -> dict[str, float]:
    """Species shares (sum 1.0) of a batch. A log batch is its own species; a processed batch is
    the volume-weighted mix of its input batches (outputs of one transform share the same mix)."""
    cache = {} if _cache is None else _cache
    if node.batch.id in cache:
        return cache[node.batch.id]
    if node.is_log:
        result = {species_key(node.batch.species): 1.0}
    else:
        total = sum(p.batch.volume for p in node.parents)
        result: dict[str, float] = {}
        for p in node.parents:
            for sp, share in composition(p, cache).items():
                result[sp] = result.get(sp, 0.0) + share * p.batch.volume / total
    cache[node.batch.id] = result
    return result


def _iso(ts: int) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _party(address: str | None, ledger: LedgerService) -> dict[str, Any] | None:
    if not address:
        return None
    p = ledger.participant(address)
    acc = accounts.BY_ADDRESS.get(address.lower())
    contact = CONTACTS.get(acc.key, {}) if acc else {}
    return {
        "name": p.name if p else accounts.name_of(address),
        "role": p.role.value if p else None,
        "ledger_address": address,
        "postal_address": contact.get("address"),
        "email": contact.get("email"),
    }


def _polygon_stats(geojson: dict[str, Any] | None) -> dict[str, Any]:
    """Centroid (lon, lat) and approximate area in hectares of the first polygon ring."""
    try:
        ring = geojson["geometry"]["coordinates"][0]  # type: ignore[index]
        lons, lats = [c[0] for c in ring], [c[1] for c in ring]
        lat0 = sum(lats) / len(lats)
        kx, ky = 111_320 * math.cos(math.radians(lat0)), 110_574
        pts = [(lon * kx, lat * ky) for lon, lat in zip(lons, lats, strict=True)]
        area = (
            abs(
                sum(
                    x1 * y2 - x2 * y1
                    for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1], strict=True)
                )
            )
            / 2
        )
        return {
            "centroid": [round(sum(lons) / len(lons), 6), round(lat0, 6)],
            "area_ha": round(area / 10_000, 2),
        }
    except (TypeError, KeyError, IndexError, ZeroDivisionError):
        return {"centroid": None, "area_ha": None}


def _plot_entry(ev: PlotEvidence) -> dict[str, Any]:
    p = ev.plot
    permit = ev.permit
    return {
        "plot_id": p.id,
        "label": p.label,
        "country": COUNTRY,
        "owner": p.owner,
        "geolocation": {
            "geojson": ev.geojson,
            "on_chain_hash": p.geo_hash,
            "verified": ev.geo_status == "verified",
            **_polygon_stats(ev.geojson),
        },
        "deforestation_free": {  # Art. 9(1)(g)
            "cutoff_date": "2020-12-31",
            "check_done": p.check_done,
            "passed": p.check_passed,
            "checked_at": _iso(p.checked_at) if p.check_done else None,
            "evidence_hash": p.evidence_hash if p.check_done else None,
            "evidence_verified": ev.evidence_status == "verified",
            "evidence_report": ev.evidence_report,
        },
        "legality": {  # Art. 9(1)(h)
            "permit_id": permit.id if permit else None,
            "permit_number": (ev.permit_doc or {}).get("number"),
            "permit_issuer": (ev.permit_doc or {}).get("issuer"),
            "cutting_rights_holder": permit.harvester if permit else None,
            "planned_volume_m3": permit.planned(p.id) / LITRES_PER_M3 if permit else None,
            "valid_until": _iso(permit.valid_until) if permit else None,
            "permit_doc_hash": permit.doc_hash if permit else None,
            "permit_doc_verified": ev.permit_status == "verified",
        },
        "eudr_compliant": ev.compliant,
    }


def _custody(trace: Trace, ledger: LedgerService) -> list[dict[str, Any]]:
    evs: list[tuple[int, LedgerEvent, int]] = []
    for node in trace.nodes.values():
        for e in node.events:
            evs.append((e.block, e, node.batch.id))
    seen: set[tuple[int, int]] = set()
    rows = []
    for _, e, bid in sorted(evs, key=lambda t: (t[0], t[1].log_index)):
        if (e.block, e.log_index) in seen and e.name == "BatchTransformed":
            continue  # same event is listed under each input/output batch
        seen.add((e.block, e.log_index))
        a = e.args
        rows.append(
            {
                "time": _iso(e.timestamp),
                "event": e.name,
                "batch_id": a.get("tokenId", bid),
                "from": _party(a.get("from"), ledger)["name"] if a.get("from") else None,
                "to": _party(a.get("to") or a.get("holder") or a.get("processor"), ledger)["name"]
                if (a.get("to") or a.get("holder") or a.get("processor"))
                else None,
                "tx_hash": e.tx_hash,
            }
        )
    return rows


def compile_dds(
    ledger: LedgerService,
    docs: DocumentStore,
    token_id: int,
    customer: str | None = None,
    trace: Trace | None = None,
) -> dict[str, Any]:
    """DDS data for one batch. `customer` is free text: the buyer is outside the ledger."""
    started = time.perf_counter()
    trace = trace or trace_batch(ledger, docs, token_id)
    root = trace.root
    b = root.batch

    mix = composition(root)
    species = [
        {
            "common_name": sp,
            "scientific_name": SPECIES[sp][0] if sp in SPECIES else None,
            "share": round(share, 4),
        }
        for sp, share in sorted(mix.items(), key=lambda kv: -kv[1])
    ]
    density = sum(
        share * (SPECIES[sp][1] if sp in SPECIES else UNKNOWN_DENSITY) for sp, share in mix.items()
    )
    volume_m3 = b.volume / LITRES_PER_M3

    mints = [e.timestamp for n in trace.log_nodes for e in n.events if e.name == "BatchMinted"]
    # Last custody step into the current holder gives the supplier; else the producer itself.
    accepted = [e for e in root.events if e.name == "TransferAccepted"]
    transformed = [
        e for e in root.events if e.name == "BatchTransformed" and b.id in e.args["outputIds"]
    ]
    if accepted:
        supplier_addr = accepted[-1].args["from"]
    elif transformed:
        supplier_addr = transformed[-1].args["processor"]
    else:
        supplier_addr = b.holder
    customer_party: dict[str, Any] | None = None
    if b.pending_offer:
        customer_party = _party(b.pending_offer, ledger)
    elif customer:
        customer_party = {"name": customer, "note": "entered by the exporter, not on the ledger"}

    dds = {
        "statement_type": "EUDR due diligence statement data (prototype, not filed)",
        "regulation": "Regulation (EU) 2023/1115, Art. 9(1)",
        "batch_id": b.id,
        "eudr_ready": trace.ready,
        "not_ready_reasons": trace.reasons,
        "warnings": trace.warnings,
        "product": {  # (a)
            "hs_code": hs_code(root.is_log)["code"],
            "hs_description": hs_code(root.is_log)["description"],
            "trade_name": b.species,
            "species": species,
        },
        "quantity": {  # (b)
            "volume_m3": volume_m3,
            "net_mass_kg": round(volume_m3 * density),
            "assumed_density_kg_per_m3": round(density),
            "density_note": "air-dried average per species, volume-weighted over the input logs",
        },
        "country_of_production": COUNTRY,  # (c)
        "production_period": {  # (d) — felling dates proxied by the log batches' mint time
            "from": _iso(min(mints)) if mints else None,
            "to": _iso(max(mints)) if mints else None,
            "basis": "BatchMinted timestamps of the log batches in the ancestry",
        },
        "plots": [_plot_entry(ev) for ev in trace.plots.values()],  # (d), (g), (h)
        "operator": _party(b.holder, ledger),
        "supplier": _party(supplier_addr, ledger),  # (e)
        "customer": customer_party,  # (f)
        "custody_history": _custody(trace, ledger),
        "ancestry": [
            {
                "batch_id": n.batch.id,
                "species": n.batch.species,
                "volume_m3": n.batch.volume / LITRES_PER_M3,
                "parents": n.batch.parents,
                "status": n.batch.status.name.lower(),
                "doc_hash": n.batch.doc_hash,
                "doc_status": n.doc.status,
            }
            for n in sorted(trace.nodes.values(), key=lambda n: n.batch.id)
        ],
    }
    dds["generated_in_ms"] = round((time.perf_counter() - started) * 1000, 1)  # metric M5
    return dds
