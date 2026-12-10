"""WP4: documents, oracles, trace, DDS, auditor view — on the fake ledger (and chain if enabled)."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from app import demo_scenario
from app.documents import DocumentStore, canonical_json, on_chain_hashes
from app.hashing import sha256_hex, sha256_json
from app.ledger.base import LedgerError
from app.oracles import permit_registry, satellite
from app.services.dds import compile_dds
from app.services.trace import trace_batch


@pytest.fixture
def docs(tmp_path) -> DocumentStore:
    return DocumentStore(tmp_path / "docs")


@pytest.fixture
def story(ledger, docs):
    return demo_scenario.run(ledger, docs)


# ------------------------------------------------------------------ documents
def test_store_is_content_addressed(docs):
    h = docs.put(b"hello", "a.txt")
    assert h == sha256_hex(b"hello") and docs.get(h) == b"hello" and docs.status(h) == "verified"
    assert docs.status(sha256_hex(b"other")) == "missing"


def test_json_hash_matches_sha256_json(docs):
    obj = {"b": 1, "a": [1, 2]}
    assert docs.put_json(obj) == sha256_json(obj)
    assert sha256_hex(canonical_json(obj)) == sha256_json(obj)


def test_tampered_file_is_detected(docs):
    h = docs.put(b"permit")
    docs._path(h).write_bytes(b"forged permit")
    assert docs.status(h) == "corrupt" and docs.get(h) is None


def test_bad_hash_cannot_escape_the_store(docs):
    assert docs.get("../../etc/passwd") is None
    assert docs.status("0x../x") == "missing"


# ------------------------------------------------------------------ oracles
def test_permit_import_records_document_hash(ledger, docs):
    for label in ("Plot A", "Plot B"):
        ledger.register_plot("forest_owner", docs.put_json({"p": label}), label)
    pid = permit_registry.import_permit(ledger, docs, "P-0815")
    permit = ledger.get_permit(pid)
    doc = docs.get_json(permit.doc_hash)
    assert doc["number"] == "P-0815" and doc["type"] == "felling_permit"
    assert permit.planned_volumes == [20_000, 15_000]


def test_permit_import_needs_registered_plots_and_known_number(ledger, docs):
    with pytest.raises(permit_registry.PermitImportError, match="not registered"):
        permit_registry.import_permit(ledger, docs, "P-0815")
    with pytest.raises(permit_registry.PermitImportError, match="no permit"):
        permit_registry.import_permit(ledger, docs, "P-nope")


def test_satellite_evidence_report_hash_on_chain(ledger, docs):
    pid = ledger.register_plot("forest_owner", docs.put_json({"p": 1}), "Plot X (FAIL)")
    res = satellite.check_plot(ledger, docs, pid)
    plot = ledger.get_plot(pid)
    report = docs.get_json(plot.evidence_hash)
    assert not res.passed and not plot.check_passed
    assert report["result"] == "FAIL" and report["plot_label"] == "Plot X (FAIL)"


# ------------------------------------------------------------------ scenario + trace
def test_demo_scenario_outcomes(ledger, story):
    assert ledger.is_eudr_ready(story["E-1"]) and ledger.is_eudr_ready(story["E-2"])
    assert story["rejected"] == "PlotNotCompliant"
    assert not ledger.is_eudr_ready(story["S-60"])
    assert ledger.get_batch(story["E-1"]).volume + ledger.get_batch(story["E-2"]).volume == 33_000


def test_trace_reaches_all_origin_plots(ledger, docs, story):
    t = trace_batch(ledger, docs, story["E-1"])
    assert t.ready and not t.reasons and not t.warnings
    assert set(t.nodes) == {story[k] for k in ("E-1", "S-45", "L-17", "L-22")}
    assert sorted(n.batch.id for n in t.log_nodes) == [story["L-17"], story["L-22"]]
    assert {ev.plot.label for ev in t.plots.values()} == {"Plot A", "Plot B", "Plot C", "Plot D"}


def test_trace_explains_failed_later_check(ledger, docs, story):
    t = trace_batch(ledger, docs, story["S-60"])
    assert not t.ready
    assert any("Plot G" in r and "FAILED" in r for r in t.reasons)


def test_trace_reasons_agree_with_chain_for_every_batch(ledger, docs, story):
    for b in ledger.list_batches():
        t = trace_batch(ledger, docs, b.id)
        assert t.ready == ledger.is_eudr_ready(b.id)
        assert t.ready == (not t.reasons)


def test_trace_flags_missing_geometry_file(ledger, tmp_path, story, docs):
    empty = DocumentStore(tmp_path / "empty")
    t = trace_batch(ledger, empty, story["E-1"])
    assert t.ready  # the on-chain verdict is unaffected …
    assert t.warnings  # … but the evidence gap is visible


def test_unknown_batch(ledger, docs):
    with pytest.raises(LedgerError) as e:
        trace_batch(ledger, docs, 99)
    assert e.value.code == "UnknownBatch"


# ------------------------------------------------------------------ DDS
def test_dds_covers_art9_items_for_e1(ledger, docs, story):
    d = compile_dds(ledger, docs, story["E-1"])
    assert d["eudr_ready"] and d["product"]["hs_code"] == "4407"
    names = {s["scientific_name"] for s in d["product"]["species"]}
    assert names == {"Picea abies", "Pinus sylvestris"}
    assert abs(sum(s["share"] for s in d["product"]["species"]) - 1) < 1e-3
    assert d["quantity"]["volume_m3"] == 20.0
    # 50/50 spruce (450) + pine (510) by volume (30 m³ each) -> 480 kg/m³
    assert (
        d["quantity"]["assumed_density_kg_per_m3"] == 480 and d["quantity"]["net_mass_kg"] == 9600
    )
    assert d["country_of_production"] == "LV"
    assert len(d["plots"]) == 4
    for p in d["plots"]:
        assert p["geolocation"]["verified"] and p["geolocation"]["area_ha"] > 0
        assert p["deforestation_free"]["passed"] and p["deforestation_free"]["evidence_verified"]
        assert p["legality"]["permit_doc_verified"] and p["legality"]["permit_number"]
    assert d["production_period"]["from"] and d["production_period"]["to"]
    assert d["supplier"]["name"] == "Zāģētava Vidzeme SIA"
    assert d["operator"]["name"] == "Baltic Timber Export SIA"
    assert d["operator"]["email"]
    json.dumps(d)  # serialisable


def test_dds_for_not_ready_batch_lists_reason(ledger, docs, story):
    d = compile_dds(ledger, docs, story["S-60"], customer="Buyer GmbH")
    assert not d["eudr_ready"] and d["not_ready_reasons"]
    assert d["product"]["species"][0]["scientific_name"] == "Betula pendula"
    assert d["customer"]["name"] == "Buyer GmbH"


def test_all_on_chain_hashes_resolve_to_documents(ledger, docs, story):
    refs = on_chain_hashes(ledger)
    assert refs and all(docs.status(h) == "verified" for h in refs)


# ------------------------------------------------------------------ web
@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("LEDGER", "fake")
    monkeypatch.setenv("SEED", "full")
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c


def login(client, actor):
    client.post("/login", data={"actor": actor})


def test_exporter_sees_dds_html_and_json(client):
    login(client, "exporter")
    r = client.get("/dds/4")
    assert r.status_code == 200 and "Picea abies" in r.text and "Pinus sylvestris" in r.text
    j = client.get("/dds/4.json")
    assert j.headers["content-disposition"].startswith("attachment")
    assert j.json()["batch_id"] == 4 and j.json()["eudr_ready"]


def test_trace_page_shows_reasons_for_not_ready(client):
    login(client, "exporter")
    r = client.get("/trace/7")  # S-60
    assert r.status_code == 200 and "not EUDR-ready" in r.text and "Plot G" in r.text


def test_haulier_cannot_open_dds(client):
    login(client, "haulier")
    r = client.get("/dds/4")
    assert r.status_code == 403 and "only available to the exporter and the auditor" in r.text


def test_auditor_audit_view(client):
    login(client, "auditor")
    r = client.get("/audit")
    assert r.status_code == 200 and "/trace/4" in r.text
    assert client.get("/trace?batch=4", follow_redirects=False).headers["location"] == "/trace/4"
    assert client.get("/dds/4").status_code == 200


def test_unknown_batch_page_is_a_clean_error(client):
    login(client, "auditor")
    assert client.get("/trace/999").status_code == 400


def test_verify_uploaded_document(client):
    login(client, "auditor")
    permit = permit_registry.permit_document(permit_registry.PERMITS["P-0815"], 0)
    # An unrelated file is not on the ledger
    r = client.post("/documents/verify", files={"file": ("x.txt", b"forged")})
    assert "No on-chain record" in r.text
    # A stored document, uploaded back, matches
    app_docs = client.app.state.documents
    ledger = client.app.state.ledger
    h = ledger.get_permit(1).doc_hash
    r = client.post("/documents/verify", files={"file": ("p.json", app_docs.get(h))})
    assert "Matches the ledger" in r.text and "permit #1" in r.text
    assert permit["number"] == "P-0815"


def test_document_download_and_bad_hash(client):
    login(client, "auditor")
    h = client.app.state.ledger.get_permit(1).doc_hash
    assert client.get(f"/documents/{h}").status_code == 200
    assert client.get("/documents/0x" + "ab" * 32).status_code == 404
    assert client.get("/documents/nothex").status_code == 404
    assert client.get("/documents").status_code == 200


def test_import_permit_action_is_harvester_only(monkeypatch):
    monkeypatch.setenv("LEDGER", "fake")
    monkeypatch.setenv("SEED", "full")
    from app.main import create_app

    with TestClient(create_app()) as c:
        login(c, "exporter")
        assert c.post("/permits/import", data={"number": "P-0815"}).status_code == 400
        login(c, "harvester")
        assert c.get("/permits").status_code == 200


# ------------------------------------------------------------------ WP3 + WP4 together
def test_ui_registered_plot_and_imported_permit_resolve_in_document_store(client):
    docs = client.app.state.documents
    ledger = client.app.state.ledger
    login(client, "forest_owner")
    geo = client.get("/plots/sample.geojson?label=Plot E").content
    client.post("/plots", data={"label": "Plot E"}, files={"geojson": ("e.geojson", geo)})
    plot = ledger.get_plot(ledger.plot_count())
    assert plot.label == "Plot E"
    assert (
        docs.status(plot.geo_hash) == "verified" and docs.status(plot.evidence_hash) == "verified"
    )
    assert docs.get_json(plot.evidence_hash)["result"] == "PASS"


def test_dashboard_links_to_trace_page(client):
    login(client, "exporter")
    assert 'href="/trace/4"' in client.get("/dashboard").text
