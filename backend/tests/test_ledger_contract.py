"""Shared behaviour suite: every rule in docs/contract-spec.md, run against every LedgerService.

FakeLedger must pass today. ChainLedger must pass by milestone M2 (Thursday):
    LEDGER_TEST_CHAIN=1 pytest tests/test_ledger_contract.py
Contract unit tests (Hardhat) stay the primary tests for the Solidity code; this suite proves the
Python side and the contracts agree.
"""

from __future__ import annotations

from app.accounts import address_of
from app.hashing import sha256_hex
from app.ledger.base import ZERO_HASH, LedgerError, LedgerService, Output, Role, Status

DAY = 24 * 3600
H = sha256_hex  # shorthand: H(b"x") -> "0x…"


def expect_error(code: str):
    class _Ctx:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            assert exc_type is LedgerError, f"expected LedgerError({code}), got {exc_type}"
            assert exc.code == code, f"expected {code}, got {exc.code}"
            return True

    return _Ctx()


# ---------------------------------------------------------------- helpers
def plot(ledger: LedgerService, label: str, passed: bool = True) -> int:
    pid = ledger.register_plot("forest_owner", H(label.encode()), label)
    ledger.record_check("oracle", pid, passed, H(b"evidence " + label.encode()))
    return pid


def permit(ledger: LedgerService, plots: list[int], volume: int = 35_000, days: int = 30) -> int:
    return ledger.record_permit(
        "oracle", address_of("harvester"), plots, volume, ledger.now() + days * DAY, H(b"permit")
    )


def logs(ledger: LedgerService, volume: int = 30_000) -> tuple[int, list[int], int]:
    """Two compliant plots, a permit, and a minted log batch held by the harvester."""
    a, b = plot(ledger, "Plot A"), plot(ledger, "Plot B")
    p = permit(ledger, [a, b])
    tid = ledger.mint_from_permit("harvester", p, [a, b], "spruce logs", volume, H(b"note"))
    return p, [a, b], tid


def hand_over(ledger: LedgerService, token: int, sender: str, recipient: str) -> None:
    ledger.offer(sender, token, address_of(recipient))
    ledger.accept(recipient, token)


# ---------------------------------------------------------------- participants
def test_demo_participants_registered(ledger):
    p = ledger.participant(address_of("sawmill"))
    assert p is not None and p.role == Role.SAWMILL
    assert ledger.participant(address_of("spare1")) is None
    assert {x.role for x in ledger.participants()} == set(Role)


def test_only_admin_registers_participants(ledger):
    with expect_error("AccessControlUnauthorizedAccount"):
        ledger.register_participant("harvester", address_of("spare1"), Role.HARVESTER, "X")


def test_participant_cannot_register_twice(ledger):
    with expect_error("AlreadyRegistered"):
        ledger.register_participant("admin", address_of("sawmill"), Role.SAWMILL, "Again")


# ---------------------------------------------------------------- plots, checks, permits
def test_register_plot(ledger):
    pid = ledger.register_plot("forest_owner", H(b"geo"), "Plot A")
    p = ledger.get_plot(pid)
    assert (pid, p.owner, p.geo_hash, p.label) == (
        1,
        address_of("forest_owner"),
        H(b"geo"),
        "Plot A",
    )
    assert not p.check_done and ledger.plot_count() == 1


def test_plot_requires_geolocation(ledger):
    with expect_error("MissingGeolocation"):
        ledger.register_plot("forest_owner", ZERO_HASH, "No geo")


def test_only_forest_owner_registers_plots(ledger):
    with expect_error("AccessControlUnauthorizedAccount"):
        ledger.register_plot("harvester", H(b"geo"), "Plot A")


def test_oracle_records_check(ledger):
    pid = ledger.register_plot("forest_owner", H(b"geo"), "Plot A")
    ledger.record_check("oracle", pid, True, H(b"ev"))
    p = ledger.get_plot(pid)
    assert p.check_done and p.check_passed and p.evidence_hash == H(b"ev") and p.checked_at > 0


def test_only_oracle_records_check(ledger):
    pid = ledger.register_plot("forest_owner", H(b"geo"), "Plot A")
    with expect_error("AccessControlUnauthorizedAccount"):
        ledger.record_check("forest_owner", pid, True, H(b"ev"))


def test_check_unknown_plot(ledger):
    with expect_error("UnknownPlot"):
        ledger.record_check("oracle", 99, True, H(b"ev"))


def test_record_permit(ledger):
    a, b = plot(ledger, "A"), plot(ledger, "B")
    pid = permit(ledger, [a, b], volume=35_000)
    p = ledger.get_permit(pid)
    assert p.harvester == address_of("harvester") and p.plot_ids == [a, b]
    assert (p.allowed_volume, p.used_volume) == (35_000, 0)
    assert ledger.permit_covers_plot(pid, a) and ledger.is_permit_valid(pid)
    assert ledger.permit_count() == 1


def test_permit_only_for_harvester(ledger):
    a = plot(ledger, "A")
    with expect_error("NotHarvester"):
        ledger.record_permit(
            "oracle", address_of("sawmill"), [a], 1000, ledger.now() + DAY, H(b"p")
        )


def test_permit_unknown_plot(ledger):
    with expect_error("UnknownPlot"):
        permit(ledger, [42])


def test_permit_expires(ledger):
    pid = permit(ledger, [plot(ledger, "A")], days=1)
    ledger.advance_time(2 * DAY)
    assert not ledger.is_permit_valid(pid)


def test_plot_compliance_needs_check_and_permit(ledger):
    pid = ledger.register_plot("forest_owner", H(b"geo"), "A")
    assert not ledger.is_plot_compliant(pid)
    ledger.record_check("oracle", pid, True, H(b"ev"))
    assert not ledger.is_plot_compliant(pid)  # no permit yet
    permit(ledger, [pid])
    assert ledger.is_plot_compliant(pid)


def test_failed_check_is_not_compliant(ledger):
    pid = plot(ledger, "A", passed=False)
    permit(ledger, [pid])
    assert not ledger.is_plot_compliant(pid)


# ---------------------------------------------------------------- minting
def test_mint_log_batch(ledger):
    p, plots, tid = logs(ledger, volume=30_000)
    b = ledger.get_batch(tid)
    assert (b.volume, b.origin_plots, b.parents, b.permit_id) == (30_000, plots, [], p)
    assert b.status == Status.ACTIVE and b.holder == address_of("harvester")
    assert b.pending_offer is None
    assert ledger.get_permit(p).used_volume == 30_000
    assert ledger.is_eudr_ready(tid) and ledger.batch_count() == 1


def test_mint_within_permitted_volume(ledger):
    p, plots, _ = logs(ledger, volume=30_000)  # permit allows 35 000
    with expect_error("PermitVolumeExceeded"):
        ledger.mint_from_permit("harvester", p, plots, "spruce logs", 5_001, H(b"n"))
    ledger.mint_from_permit("harvester", p, plots, "spruce logs", 5_000, H(b"n"))


def test_only_harvester_mints(ledger):
    a = plot(ledger, "A")
    p = permit(ledger, [a])
    with expect_error("AccessControlUnauthorizedAccount"):
        ledger.mint_from_permit("sawmill", p, [a], "logs", 1000, H(b"n"))


def test_only_permit_holder_mints(ledger):
    ledger.register_participant("admin", address_of("spare1"), Role.HARVESTER, "Other harvester")
    a = plot(ledger, "A")
    p = permit(ledger, [a])  # issued to "harvester"
    with expect_error("NotPermitHolder"):
        ledger.mint_from_permit("spare1", p, [a], "logs", 1000, H(b"n"))


def test_mint_with_expired_permit(ledger):
    a = plot(ledger, "A")
    p = permit(ledger, [a], days=1)
    ledger.advance_time(2 * DAY)
    with expect_error("PermitInvalid"):
        ledger.mint_from_permit("harvester", p, [a], "logs", 1000, H(b"n"))


def test_mint_plot_not_in_permit(ledger):
    a, b = plot(ledger, "A"), plot(ledger, "B")
    p = permit(ledger, [a])
    permit(ledger, [b])
    with expect_error("PlotNotInPermit"):
        ledger.mint_from_permit("harvester", p, [a, b], "logs", 1000, H(b"n"))


def test_mint_requires_compliant_plot(ledger):
    a = plot(ledger, "A", passed=False)
    p = permit(ledger, [a])
    with expect_error("PlotNotCompliant"):
        ledger.mint_from_permit("harvester", p, [a], "logs", 1000, H(b"n"))


def test_mint_zero_volume(ledger):
    a = plot(ledger, "A")
    p = permit(ledger, [a])
    with expect_error("InvalidVolume"):
        ledger.mint_from_permit("harvester", p, [a], "logs", 0, H(b"n"))


# ---------------------------------------------------------------- custody
def test_offer_and_accept(ledger):
    _, _, tid = logs(ledger)
    ledger.offer("harvester", tid, address_of("haulier"))
    b = ledger.get_batch(tid)
    assert b.holder == address_of("harvester") and b.pending_offer == address_of("haulier")
    ledger.accept("haulier", tid)
    b = ledger.get_batch(tid)
    assert b.holder == address_of("haulier") and b.pending_offer is None


def test_only_recipient_accepts(ledger):
    _, _, tid = logs(ledger)
    ledger.offer("harvester", tid, address_of("haulier"))
    with expect_error("NotOfferRecipient"):
        ledger.accept("sawmill", tid)


def test_accept_without_offer(ledger):
    _, _, tid = logs(ledger)
    with expect_error("NoOffer"):
        ledger.accept("haulier", tid)


def test_only_holder_offers(ledger):
    _, _, tid = logs(ledger)
    with expect_error("NotHolder"):
        ledger.offer("haulier", tid, address_of("sawmill"))


def test_offer_to_unregistered(ledger):
    _, _, tid = logs(ledger)
    with expect_error("UnknownParticipant"):
        ledger.offer("harvester", tid, address_of("spare2"))


def test_offer_to_self(ledger):
    _, _, tid = logs(ledger)
    with expect_error("SelfOffer"):
        ledger.offer("harvester", tid, address_of("harvester"))


def test_cancel_offer(ledger):
    _, _, tid = logs(ledger)
    ledger.offer("harvester", tid, address_of("haulier"))
    ledger.cancel_offer("harvester", tid)
    assert ledger.get_batch(tid).pending_offer is None
    with expect_error("NoOffer"):
        ledger.accept("haulier", tid)
    with expect_error("NoOffer"):
        ledger.cancel_offer("harvester", tid)


def test_new_offer_replaces_old(ledger):
    _, _, tid = logs(ledger)
    ledger.offer("harvester", tid, address_of("haulier"))
    ledger.offer("harvester", tid, address_of("sawmill"))
    with expect_error("NotOfferRecipient"):
        ledger.accept("haulier", tid)
    ledger.accept("sawmill", tid)


# ---------------------------------------------------------------- transform
def _two_log_batches_at_sawmill(ledger) -> tuple[int, int, list[int]]:
    a, b, c, d = (plot(ledger, x) for x in "ABCD")
    p1, p2 = permit(ledger, [a, b]), permit(ledger, [c, d], volume=34_000)
    l17 = ledger.mint_from_permit("harvester", p1, [a, b], "spruce logs", 30_000, H(b"n1"))
    l22 = ledger.mint_from_permit("harvester", p2, [c, d], "pine logs", 30_000, H(b"n2"))
    for t in (l17, l22):
        hand_over(ledger, t, "harvester", "sawmill")
    return l17, l22, [a, b, c, d]


def test_transform_merges_and_inherits_origin(ledger):
    l17, l22, plots = _two_log_batches_at_sawmill(ledger)
    (s45,) = ledger.transform("sawmill", [l17, l22], [Output("sawn boards", 33_000)], H(b"saw"))
    s = ledger.get_batch(s45)
    assert s.parents == [l17, l22] and sorted(s.origin_plots) == sorted(plots)
    assert s.holder == address_of("sawmill") and s.permit_id == 0 and s.volume == 33_000
    assert ledger.get_batch(l17).status == Status.RETIRED
    assert not ledger.is_eudr_ready(l17) and ledger.is_eudr_ready(s45)


def test_transform_split(ledger):
    l17, l22, _ = _two_log_batches_at_sawmill(ledger)
    (s45,) = ledger.transform("sawmill", [l17, l22], [Output("sawn boards", 33_000)], H(b"saw"))
    e1, e2 = ledger.transform(
        "sawmill", [s45], [Output("sawn boards", 20_000), Output("sawn boards", 13_000)], H(b"s")
    )
    assert ledger.get_batch(e1).parents == [s45] and ledger.get_batch(e2).volume == 13_000
    assert ledger.get_batch(e1).origin_plots == ledger.get_batch(s45).origin_plots


def test_transform_conserves_volume(ledger):
    l17, l22, _ = _two_log_batches_at_sawmill(ledger)
    with expect_error("VolumeNotConserved"):
        ledger.transform("sawmill", [l17, l22], [Output("boards", 60_001)], H(b"s"))


def test_transform_requires_holding_inputs(ledger):
    _, _, tid = logs(ledger)  # held by harvester
    with expect_error("NotHolder"):
        ledger.transform("sawmill", [tid], [Output("boards", 1000)], H(b"s"))


def test_transform_retired_input(ledger):
    l17, l22, _ = _two_log_batches_at_sawmill(ledger)
    ledger.transform("sawmill", [l17], [Output("boards", 1000)], H(b"s"))
    with expect_error("BatchRetired"):
        ledger.transform("sawmill", [l17, l22], [Output("boards", 1000)], H(b"s"))


def test_transform_duplicate_input(ledger):
    l17, _, _ = _two_log_batches_at_sawmill(ledger)
    with expect_error("DuplicateInput"):
        ledger.transform("sawmill", [l17, l17], [Output("boards", 1000)], H(b"s"))


def test_transform_empty(ledger):
    l17, _, _ = _two_log_batches_at_sawmill(ledger)
    with expect_error("EmptyInputs"):
        ledger.transform("sawmill", [], [Output("boards", 1000)], H(b"s"))
    with expect_error("EmptyOutputs"):
        ledger.transform("sawmill", [l17], [], H(b"s"))


def test_only_sawmill_transforms(ledger):
    _, _, tid = logs(ledger)
    with expect_error("AccessControlUnauthorizedAccount"):
        ledger.transform("harvester", [tid], [Output("boards", 1000)], H(b"s"))


def test_retired_batch_cannot_be_offered(ledger):
    l17, _, _ = _two_log_batches_at_sawmill(ledger)
    ledger.transform("sawmill", [l17], [Output("boards", 1000)], H(b"s"))
    with expect_error("BatchRetired"):
        ledger.offer("sawmill", l17, address_of("exporter"))


def test_transform_clears_pending_offer(ledger):
    l17, _, _ = _two_log_batches_at_sawmill(ledger)
    ledger.offer("sawmill", l17, address_of("exporter"))
    ledger.transform("sawmill", [l17], [Output("boards", 1000)], H(b"s"))
    assert ledger.get_batch(l17).pending_offer is None


# ---------------------------------------------------------------- compliance & history
def test_eudr_ready_reflects_later_failed_check(ledger):
    _, (a, _), tid = logs(ledger)
    assert ledger.is_eudr_ready(tid)
    ledger.record_check("oracle", a, False, H(b"re-check"))
    assert not ledger.is_eudr_ready(tid)


def test_full_example_scenario(ledger):
    """Plots A–D → L-17, L-22 → haulier → sawmill → S-45 → E-1, E-2 → exporter (AGENTS.md)."""
    a, b, c, d = (plot(ledger, f"Plot {x}") for x in "ABCD")
    p1 = permit(ledger, [a, b], volume=35_000)
    p2 = permit(ledger, [c, d], volume=34_000)
    l17 = ledger.mint_from_permit("harvester", p1, [a, b], "spruce logs", 30_000, H(b"L-17"))
    l22 = ledger.mint_from_permit("harvester", p2, [c, d], "pine logs", 30_000, H(b"L-22"))
    for t in (l17, l22):
        hand_over(ledger, t, "harvester", "haulier")
        hand_over(ledger, t, "haulier", "sawmill")
    (s45,) = ledger.transform("sawmill", [l17, l22], [Output("sawn boards", 33_000)], H(b"saw"))
    e1, e2 = ledger.transform(
        "sawmill", [s45], [Output("sawn boards", 20_000), Output("sawn boards", 13_000)], H(b"s")
    )
    for t in (e1, e2):
        hand_over(ledger, t, "sawmill", "exporter")
        bt = ledger.get_batch(t)
        assert bt.holder == address_of("exporter")
        assert sorted(bt.origin_plots) == [a, b, c, d]
        assert ledger.is_eudr_ready(t)
    names = [e.name for e in ledger.events(l17)]
    assert names == [
        "BatchMinted",
        "TransferOffered",
        "TransferAccepted",
        "TransferOffered",
        "TransferAccepted",
        "BatchTransformed",
    ]
