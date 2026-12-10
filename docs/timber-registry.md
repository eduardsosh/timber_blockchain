# TimberRegistry (WP1): how it works and limitations

`contracts/contracts/TimberRegistry.sol` holds everything a batch is checked against: who the
participants are, which plots exist, what the satellite check said and which felling permits were
issued. Exact signatures and errors are in [contract-spec.md](contract-spec.md).

## How it works

| Step | Function | Signed by |
|---|---|---|
| Join the consortium | `registerParticipant` | admin |
| Register a felling site (hash of its GeoJSON) | `registerPlot` | forest owner |
| Record the 31 Dec 2020 deforestation check | `recordCheck` | oracle (mock satellite service) |
| Record a felling permit with planned volume per plot | `recordPermit` | oracle (mock State Forest Service) |
| Use up planned volume when a log batch is minted | `consumePermitVolume` | the `BatchToken` contract only |

- **One live permit per plot.** `recordPermit` reverts `PlotAlreadyPermitted` while the plot's latest
  permit is still valid, so two permits cannot stack two volume caps on one site (ADR-0009).
- **Per-plot cap.** `consumePermitVolume` checks each plot separately. A revert undoes the whole
  transaction, so a batch is either fully accounted for or not created.
- **Compliance** (`isPlotCompliant`) means geolocation, a passed check and a recorded permit. Expiry
  of the permit is ignored on purpose (ADR-0010); validity is enforced when the batch is minted.
- **Wiring.** `setBatchToken` can be called once. `scripts/deploy.ts` deploys both contracts, links
  them, registers demo accounts 1–7 and writes `contracts/deployments/localhost.json`.
- **Python side.** `ChainLedger` maps the registry methods 1:1; `participants()` is rebuilt from
  `ParticipantRegistered` events.

## Tests

`contracts/test/TimberRegistry.ts` covers the registry rules and the errors it raises
(`UnknownParticipant` is declared in the interface but raised only by `BatchToken`). The shared suite
runs against the chain with `LEDGER_TEST_CHAIN=1` ([development.md](development.md#test)).

## Limitations (prototype)

- **Oracle trust.** The contract cannot tell whether a check result or permit is true. One mock
  account stands for both the State Forest Service and the satellite service.
- **Duplicate geometry is accepted.** The same `geoHash` can be registered twice, giving two plots
  that can each receive a permit and a volume cap. Overlapping polygons are not detected at all; this
  needs an off-chain spatial check before the oracle issues a permit.
- **Roles have two records.** `BatchToken` reads `participant(addr).role`, while the registry's own
  functions use AccessControl. The inherited `grantRole`, `revokeRole` and `renounceRole` change only
  the latter, so `revokeRole` does not stop a harvester from minting or a sawmill from transforming.
  `registerParticipant` also does not validate the role id: role `0` is `DEFAULT_ADMIN_ROLE`, so
  registering with it makes the account an admin, and since its stored role is then 0 it can be
  registered again. There is no way to deregister a company.
- **No permit correction or revocation.** A wrong permit, or one whose planned volume is used up,
  blocks a new permit for its plots until `validUntil`.
- **Little input validation on permits.** A `validUntil` in the past is accepted, and the registry
  does not check the plot owner's consent (cutting rights stay off-chain, ADR-0011).
- **Checks keep only the latest result.** Earlier results remain visible in `CheckRecorded` events. A
  later failed check makes existing batches from that plot not EUDR-ready.
- **Loops over plot lists** (duplicate detection is O(n²)) are fine for permits with a few felling
  sites, not for very long lists.
