# 0011. Who registers what: owner registers plots, the State Forest Service records permits

- Status: Accepted
- Date: 2026-12-08

## Context
The one-pager: "The forest owner or harvester registers a felling: plot geolocation and the felling
permit issued by the State Forest Service." In Latvia the permit is issued to the forest owner (or
lawful holder) on their application (MK 935 p.74). Harvesting companies typically buy the standing
timber of a felling site from the owner (a cutting-rights / standing-timber purchase contract) and
then fell it under that permit. EUDR Art. 9(1)(h) asks for evidence of legal production, including
"any arrangement conferring the right to use the respective area".

## Decision
- The **forest owner** registers the plot (felling site) with its geolocation hash — the owner has
  the cadastral and inventory data.
- The **permit is recorded on-chain by the State Forest Service oracle**, not typed in by a market
  participant, so the authorisation comes from the authority's data (oracle problem, ADR-0002 §
  consequences). It names the **harvester holding the cutting rights** for those plots.
- The permit's `docHash` covers the permit document *and* the cutting-rights contract.

## Alternatives considered
- **Harvester enters the permit** — simpler UI, but a party with an interest in the outcome would
  enter the authorising data; weakens the trust argument.
- **Permit issued to the owner, separate on-chain cutting-rights transfer** — closest to reality,
  but adds a contract flow that does not change the EUDR evidence. Future work.

## Consequences
In the demo the harvester triggers "import permit P-0815" and the backend's oracle account writes
it. The paper should describe the two real documents (permit + cutting-rights contract) and how
they are condensed into one on-chain record.
