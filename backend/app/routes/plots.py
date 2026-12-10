"""Forest owner: register a plot from a GeoJSON polygon and list plots with their check status.

Registering a plot (ADR-0012):
1. The GeoJSON is validated and stored off-chain in canonical form (app.documents);
   `geoHash` = SHA-256 of that canonical JSON (same as app.hashing.sha256_json, used by dev_seed).
2. `registerPlot(geoHash, label)` is signed by the forest owner.
3. The mock satellite oracle checks the polygon against the 2020 cut-off right away and the
   backend records the result through the `oracle` account (`recordCheck`), with the hash of a
   stored JSON evidence report. In reality this would be an independent service (oracle problem).
"""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse, RedirectResponse

from app import documents
from app.accounts import DemoAccount
from app.dev_seed import demo_plot_geojson
from app.hashing import sha256_json
from app.ledger.base import LedgerError, LedgerService
from app.oracles import satellite
from app.web import FormError, current_account, flash, get_ledger, render

router = APIRouter()

MAX_GEOJSON_BYTES = 1_000_000
POLYGON_TYPES = ("Polygon", "MultiPolygon")


def parse_geojson(data: bytes) -> dict[str, Any]:
    """Accept a Feature, a FeatureCollection with exactly one feature, or a bare (Multi)Polygon
    geometry. Returns a Feature. Raises FormError."""
    if not data.strip():
        raise FormError("Choose a GeoJSON file with the plot polygon.")
    if len(data) > MAX_GEOJSON_BYTES:
        raise FormError("The GeoJSON file is too large (max 1 MB).")
    try:
        obj = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise FormError("The file is not valid JSON.") from None
    if not isinstance(obj, dict):
        raise FormError("The file is not a GeoJSON object.")
    if obj.get("type") == "FeatureCollection":
        features = obj.get("features") or []
        if len(features) != 1:
            raise FormError(
                "Upload one plot: the FeatureCollection must contain exactly 1 feature."
            )
        obj = features[0]
    if obj.get("type") in POLYGON_TYPES:
        obj = {"type": "Feature", "properties": {}, "geometry": obj}
    geometry = obj.get("geometry") if obj.get("type") == "Feature" else None
    if not isinstance(geometry, dict) or geometry.get("type") not in POLYGON_TYPES:
        raise FormError("The plot must be a GeoJSON Polygon or MultiPolygon.")
    if not geometry.get("coordinates"):
        raise FormError("The polygon has no coordinates.")
    if not isinstance(obj.get("properties"), dict):
        obj["properties"] = {}
    return obj


def run_satellite_check(ledger: LedgerService, plot_id: int, label: str, feature: dict) -> bool:
    """Mock oracle: run the 2020 cut-off check and record it on-chain as the `oracle` account."""
    result = satellite.check(label, feature)
    evidence = {
        "type": "deforestation-check",
        "source": "mock satellite service (TimberTrace prototype)",
        "cutoff": "2020-12-31",
        "plotId": plot_id,
        "label": label,
        "geoHash": sha256_json(feature),
        "passed": result.passed,
        "reason": result.reason,
    }
    ledger.record_check("oracle", plot_id, result.passed, documents.store_json(evidence))
    return result.passed


def _page(request: Request, ledger: LedgerService, me: DemoAccount, status_code=200, **extra):
    mine = me.address.lower()
    plots = [p for p in ledger.list_plots() if p.owner.lower() == mine]
    compliant = {p.id: ledger.is_plot_compliant(p.id) for p in plots}
    return render(
        request, "plots.html", status_code=status_code, plots=plots, compliant=compliant, **extra
    )


@router.get("/plots")
def plots_page(
    request: Request,
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
):
    return _page(request, ledger, me)


@router.post("/plots")
async def register_plot(
    request: Request,
    label: str = Form(""),
    geojson: UploadFile | None = File(None),
    me: DemoAccount = Depends(current_account),
    ledger: LedgerService = Depends(get_ledger),
):
    data = await geojson.read() if geojson is not None else b""
    try:
        feature = parse_geojson(data)
        label = label.strip() or str(feature["properties"].get("label") or "").strip()
        if not label:
            raise FormError("Enter a label (e.g. the cadastral number).")
        geo_hash = documents.store_json(feature)
        plot_id = ledger.register_plot(me.key, geo_hash, label)
    except (FormError, LedgerError) as e:
        return _page(request, ledger, me, status_code=400, error=e, label=label)
    passed = run_satellite_check(ledger, plot_id, label, feature)
    if passed:
        flash(request, f"Plot “{label}” registered (#{plot_id}). Deforestation check passed.")
    else:
        flash(
            request,
            f"Plot “{label}” registered (#{plot_id}), but the deforestation check "
            "FAILED — timber from it can never become EUDR-ready.",
            "info",
        )
    return RedirectResponse("/plots", status_code=303)


@router.get("/plots/sample.geojson")
def sample_geojson(label: str = "Plot E", deforested: bool = False):
    """A small demo polygon to try the upload with (deforested=true makes the mock check fail)."""
    feature = demo_plot_geojson(label, 25.35, 57.22)
    if deforested:
        feature["properties"]["deforested_after_2020"] = True
    filename = "sample-plot-deforested.geojson" if deforested else "sample-plot.geojson"
    return JSONResponse(
        feature,
        media_type="application/geo+json",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
