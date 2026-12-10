"""WP3 supply-chain UI on the seeded fake ledger (`client` fixture: conftest.py).

Seed (app/dev_seed.py): plots A–D (#1–#4, checked); permits P-0815 (#1: A 20 m³, B 15 m³ planned)
and P-0932 (#2: C 18 m³, D 16 m³); batches L-17 (#1, spruce, 17 from A + 13 from B) and L-22 (#2,
pine, 16 from C + 14 from D) held by the harvester. Remaining planned: A 3, B 2, C 2, D 2 m³.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from app import accounts
from app.web import ERROR_MESSAGES, FormError, parse_m3

HX = {"HX-Request": "true"}
HAULIER = accounts.address_of("haulier")
SAWMILL = accounts.address_of("sawmill")
EXPORTER = accounts.address_of("exporter")


def login(client, key: str) -> None:
    client.post("/login", data={"actor": key})


def ledger(client):
    return client.app.state.ledger


def hand_over(client, token_id: int, sender: str, recipient_key: str) -> None:
    login(client, sender)
    r = client.post(f"/batches/{token_id}/offer", data={"to": accounts.address_of(recipient_key)})
    assert r.status_code == 200, r.text
    login(client, recipient_key)
    assert client.post(f"/batches/{token_id}/accept").status_code == 200


# ---------------------------------------------------------------------- helpers
@pytest.mark.parametrize(
    "text, litres", [("30", 30_000), ("12.5", 12_500), ("12,5", 12_500), ("0.001", 1)]
)
def test_parse_m3(text, litres):
    assert parse_m3(text) == litres


@pytest.mark.parametrize("text", ["", "abc", "0", "-1", "0.0001", "nan", "inf"])
def test_parse_m3_rejects(text):
    with pytest.raises(FormError):
        parse_m3(text)


def test_every_contract_error_has_a_friendly_message():
    root = Path(__file__).resolve().parents[2]
    fake = (root / "backend/app/ledger/fake.py").read_text(encoding="utf-8")
    codes = set(re.findall(r'LedgerError\(\s*"(\w+)"', fake))
    for sol in (root / "contracts/contracts/interfaces").glob("*.sol"):
        codes |= set(re.findall(r"error (\w+)\(", sol.read_text(encoding="utf-8")))
    assert codes, "no error codes found"
    assert codes <= set(ERROR_MESSAGES), codes - set(ERROR_MESSAGES)


def test_navigation_per_role(client):
    login(client, "sawmill")
    assert 'href="/transform"' in client.get("/dashboard").text
    login(client, "haulier")
    assert 'href="/transform"' not in client.get("/dashboard").text


# ---------------------------------------------------------------------- custody
def test_offer_accept_with_htmx(client):
    login(client, "harvester")
    r = client.post("/batches/1/offer", data={"to": HAULIER}, headers=HX)
    assert r.status_code == 200
    assert 'id="dashboard-body"' in r.text and 'hx-swap-oob="true"' in r.text
    assert "offered to KokVedējs SIA" in r.text  # flash
    assert "Cancel offer" in r.text  # now listed under pending offers
    assert ledger(client).get_batch(1).pending_offer == HAULIER

    login(client, "haulier")
    page = client.get("/dashboard").text
    assert "Offers waiting for you" in page and "/batches/1/accept" in page
    r = client.post("/batches/1/accept", headers=HX)
    assert r.status_code == 200 and "You now hold batch #1" in r.text
    assert ledger(client).get_batch(1).holder == HAULIER


def test_offer_without_htmx_redirects_with_flash(client):
    login(client, "harvester")
    r = client.post("/batches/1/offer", data={"to": HAULIER}, follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/dashboard"
    assert "offered to KokVedējs SIA" in client.get("/dashboard").text
    assert "offered to" not in client.get("/dashboard").text  # flash shown once


def test_offer_form_preselects_next_role(client):
    login(client, "harvester")
    page = client.get("/dashboard").text
    assert f'<option value="{HAULIER}" selected>' in page
    assert accounts.address_of("auditor") not in page  # auditors never receive timber


def test_cancel_offer(client):
    login(client, "harvester")
    client.post("/batches/1/offer", data={"to": HAULIER}, headers=HX)
    r = client.post("/batches/1/cancel", headers=HX)
    assert r.status_code == 200 and "cancelled" in r.text
    assert ledger(client).get_batch(1).pending_offer is None


def test_wrong_recipient_gets_error_in_flash_region(client):
    login(client, "harvester")
    client.post("/batches/1/offer", data={"to": HAULIER}, headers=HX)
    login(client, "sawmill")
    r = client.post("/batches/1/accept", headers=HX)
    assert r.status_code == 400
    assert r.headers["HX-Retarget"] == "#flash"
    assert "This batch was not offered to you." in r.text and "NotOfferRecipient" in r.text


def test_non_holder_cannot_offer_full_page_error(client):
    login(client, "haulier")
    r = client.post("/batches/1/offer", data={"to": SAWMILL})
    assert r.status_code == 400 and "You do not hold this batch." in r.text


# ---------------------------------------------------------------------- plots
def upload(client, feature: dict, label: str = ""):
    files = {"geojson": ("plot.geojson", json.dumps(feature).encode(), "application/geo+json")}
    return client.post("/plots", data={"label": label}, files=files, follow_redirects=False)


def test_register_plot_runs_satellite_check(client):
    login(client, "forest_owner")
    feature = client.get("/plots/sample.geojson").json()
    r = upload(client, feature, "Plot E")
    assert r.status_code == 303
    page = client.get("/plots").text
    assert "Plot E" in page and "Deforestation check passed" in page
    plot = ledger(client).get_plot(5)
    assert plot.label == "Plot E" and plot.check_done and plot.check_passed
    assert not ledger(client).is_plot_compliant(5)  # no permit yet
    assert "awaiting permit" in page


def test_register_plot_stores_geometry_off_chain(client):
    from app import documents

    login(client, "forest_owner")
    upload(client, client.get("/plots/sample.geojson").json(), "Plot E")
    plot = ledger(client).get_plot(5)
    stored = documents.path_for(plot.geo_hash)
    assert stored is not None and json.loads(stored.read_bytes())["geometry"]["type"] == "Polygon"
    assert documents.path_for(plot.evidence_hash) is not None  # check evidence report


def test_register_plot_failing_check(client):
    login(client, "forest_owner")
    feature = client.get("/plots/sample.geojson?deforested=true").json()
    upload(client, feature, "Plot X")
    assert "FAILED" in client.get("/plots").text
    assert not ledger(client).get_plot(5).check_passed


def test_register_plot_accepts_bare_polygon_and_label_from_properties(client):
    login(client, "forest_owner")
    feature = client.get("/plots/sample.geojson?label=Plot%20Q").json()
    assert upload(client, feature).status_code == 303  # label taken from properties
    assert ledger(client).get_plot(5).label == "Plot Q"
    assert upload(client, feature["geometry"], "Plot R").status_code == 303


@pytest.mark.parametrize(
    "content, message",
    [
        (b"not json", "not valid JSON"),
        (b'{"type": "Point", "coordinates": [25, 57]}', "Polygon or MultiPolygon"),
        (b"", "Choose a GeoJSON file"),
    ],
)
def test_register_plot_rejects_bad_files(client, content, message):
    login(client, "forest_owner")
    files = {"geojson": ("x.geojson", content, "application/json")}
    r = client.post("/plots", data={"label": "Bad"}, files=files)
    assert r.status_code == 400 and message in r.text
    assert ledger(client).plot_count() == 4


def test_only_forest_owner_can_register_plot(client):
    login(client, "harvester")
    r = upload(client, client.get("/plots/sample.geojson").json(), "Plot E")
    assert r.status_code == 400 and "Your role is not allowed to do this." in r.text


# ---------------------------------------------------------------------- permits + mint
def test_permits_page_shows_remaining_volume_per_plot(client):
    login(client, "harvester")
    page = client.get("/permits").text
    assert "P-0815" in page and "P-0932" in page
    assert "20 m³" in page and "17 m³" in page and "3 m³" in page  # plot A: planned, felled, left


def test_import_permit_errors(client):
    login(client, "harvester")
    r = client.post("/permits/import", data={"number": "P-9999"})
    assert r.status_code == 400 and "not found" in r.text
    r = client.post("/permits/import", data={"number": "p-0815"})
    assert r.status_code == 400 and "already been imported" in r.text


def test_import_permit_needs_registered_plots(client, monkeypatch):
    from app.oracles import permit_registry

    rec = permit_registry.PermitRecord("P-1000", {"Plot E": 20_000}, 30)
    monkeypatch.setitem(permit_registry.PERMITS, "P-1000", rec)
    login(client, "harvester")
    r = client.post("/permits/import", data={"number": "P-1000"})
    assert r.status_code == 400 and "not registered yet: Plot E" in r.text

    login(client, "forest_owner")
    upload(client, client.get("/plots/sample.geojson").json(), "Plot E")
    login(client, "harvester")
    r = client.post("/permits/import", data={"number": "P-1000"}, follow_redirects=False)
    assert r.status_code == 303
    permit = ledger(client).get_permit(3)
    assert permit.plot_ids == [5] and permit.planned_volumes == [20_000]
    assert ledger(client).is_plot_compliant(5)


def test_import_permit_for_plot_with_valid_permit_is_refused(client, monkeypatch):
    from app.oracles import permit_registry

    rec = permit_registry.PermitRecord("P-2000", {"Plot A": 5_000}, 30)
    monkeypatch.setitem(permit_registry.PERMITS, "P-2000", rec)
    login(client, "harvester")
    r = client.post("/permits/import", data={"number": "P-2000"})
    assert r.status_code == 400 and "still valid" in r.text and "PlotAlreadyPermitted" in r.text


def mint(client, volumes=("2.5", "1"), plots=("1", "2"), **overrides):
    data = {
        "permit": "1",
        "plots": list(plots),
        "volumes": list(volumes),
        "species": "spruce logs",
        "note_number": "PZ-1",
    }
    data.update(overrides)
    return client.post("/mint", data=data, follow_redirects=False)


def test_mint_page(client):
    login(client, "harvester")
    page = client.get("/mint?permit=2").text
    assert "Plot C" in page and "Plot D" in page
    assert page.count('name="volumes"') == 2 and "4 m³ remaining" in page


def test_mint_batch_with_volume_per_plot(client):
    login(client, "harvester")
    assert mint(client).status_code == 303
    b = ledger(client).get_batch(3)
    assert (b.species, b.volume, b.origin_plots, b.permit_id) == ("spruce logs", 3500, [1, 2], 1)
    permit = ledger(client).get_permit(1)
    assert permit.remaining(1) == 500 and permit.remaining(2) == 1000
    assert "registered as batch #3 (spruce logs, 3.5 m³)" in client.get("/dashboard").text


def test_mint_skips_plots_left_empty(client):
    login(client, "harvester")
    assert mint(client, volumes=("", "2")).status_code == 303
    assert ledger(client).get_batch(3).origin_plots == [2]


def test_mint_with_uploaded_delivery_note(client):
    from app.hashing import sha256_hex

    login(client, "harvester")
    files = {"note_file": ("note.pdf", b"%PDF delivery note", "application/pdf")}
    data = {
        "permit": "1",
        "plots": ["1"],
        "volumes": ["1"],
        "species": "spruce logs",
        "note_number": "PZ-2",
    }
    assert client.post("/mint", data=data, files=files, follow_redirects=False).status_code == 303
    assert ledger(client).get_batch(3).doc_hash == sha256_hex(b"%PDF delivery note")


def test_mint_over_plot_volume_shows_error_and_keeps_input(client):
    login(client, "harvester")
    r = mint(client, volumes=("1", "2.5"))  # plot B has only 2 m³ left
    assert r.status_code == 400
    assert "remaining planned volume on the permit" in r.text
    assert "Plot #2: requested 2.5 m³, remaining 2 m³." in r.text
    assert 'value="PZ-1"' in r.text and 'value="2.5"' in r.text
    assert ledger(client).batch_count() == 2
    assert ledger(client).get_permit(1).remaining(1) == 3000  # nothing consumed


def test_mint_invalid_volume_text(client):
    login(client, "harvester")
    r = mint(client, volumes=("lots", ""))
    assert r.status_code == 400 and "Plot #1: “lots” is not a number." in r.text


def test_mint_without_any_volume(client):
    login(client, "harvester")
    r = mint(client, volumes=("", ""))
    assert r.status_code == 400 and "at least one plot" in r.text


# ---------------------------------------------------------------------- transform
def to_sawmill(client):
    for tid in (1, 2):
        hand_over(client, tid, "harvester", "haulier")
        hand_over(client, tid, "haulier", "sawmill")
    login(client, "sawmill")


def transform(client, inputs, outputs, report="ZR-1"):
    data = {
        "inputs": [str(i) for i in inputs],
        "out_species": [s for s, _ in outputs],
        "out_volume": [v for _, v in outputs],
        "report_number": report,
    }
    return client.post("/transform", data=data, follow_redirects=False)


def test_transform_page_and_split_shortcut(client):
    to_sawmill(client)
    page = client.get("/transform").text
    assert 'name="inputs" value="1"' in page and 'name="inputs" value="2"' in page
    page = client.get("/transform?inputs=1&split=1").text
    assert "Split a batch" in page and page.count('value="spruce logs"') == 2


def test_balance_fragment(client):
    to_sawmill(client)
    data = {"inputs": ["1", "2"], "out_species": ["boards"], "out_volume": ["33"]}
    r = client.post("/transform/balance", data=data, headers=HX)
    assert "60 m³" in r.text and "33 m³" in r.text and "Volume is conserved" in r.text
    assert "Plot A, Plot B, Plot C, Plot D" in r.text
    data["out_volume"] = ["61"]
    r = client.post("/transform/balance", data=data, headers=HX)
    assert "exceeds input volume" in r.text and 'class="balance bad"' in r.text


def test_output_row_fragment(client):
    login(client, "sawmill")
    assert 'name="out_volume"' in client.get("/transform/output-row").text


def test_transform_rejects_volume_increase(client):
    to_sawmill(client)
    r = transform(client, [1, 2], [("sawn boards", "61")])
    assert r.status_code == 400
    assert "Output volume cannot exceed input volume." in r.text
    assert "Outputs 61 m³, inputs 60 m³." in r.text
    assert ledger(client).get_batch(1).active


def test_transform_ignores_empty_rows_and_needs_species(client):
    to_sawmill(client)
    r = transform(client, [1], [("", "5")])
    assert r.status_code == 400 and "Output 1: enter the species" in r.text
    r = transform(client, [1], [("", ""), ("planks", "5")])
    assert r.status_code == 303


def test_full_example_scenario_through_the_ui(client):
    """AGENTS.md example: L-17 + L-22 -> S-45 (33 m³) -> E-1 (20) + E-2 (13) -> exporter."""
    to_sawmill(client)
    assert transform(client, [1, 2], [("sawn boards", "33")]).status_code == 303
    s45 = ledger(client).get_batch(3)
    assert s45.parents == [1, 2] and sorted(s45.origin_plots) == [1, 2, 3, 4]
    assert not ledger(client).get_batch(1).active

    r = transform(client, [3], [("sawn boards", "20"), ("sawn boards", "13")], report="ZR-2")
    assert r.status_code == 303
    page = client.get("/dashboard").text
    assert "Transformed #3 into #4, #5" in page and "Processed batches (3)" in page

    for tid in (4, 5):
        hand_over(client, tid, "sawmill", "exporter")
    page = client.get("/dashboard").text
    assert page.count("EUDR ready") == 2
    assert [b.id for b in ledger(client).batches_held_by(EXPORTER)] == [4, 5]
