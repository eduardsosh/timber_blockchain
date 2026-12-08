# Process models

The course guidelines require BPMN or use-case diagrams. GitHub renders the Mermaid diagrams below.
Mermaid has no BPMN or UML use-case notation, so swim-lanes are drawn as subgraphs and use cases as
rounded nodes. For the paper, redraw them in a BPMN tool (e.g. bpmn.io, draw.io) using these as
the specification.

The **as-is** process is our description of typical current practice (paper / e-mail /
spreadsheets between independent companies). It is an assumption to be stated as such in the
paper, not measured data.

## 1. As-is: collecting EUDR evidence without a shared ledger

```mermaid
flowchart LR
  subgraph FO[Forest owner]
    A1[Apply to State Forest Service<br/>for felling permit] --> A2[Sell standing timber<br/>to harvester]
  end
  subgraph VMD[State Forest Service]
    V1[Issue permit<br/>apliecinājums]
  end
  subgraph H[Harvester]
    H1[Fell trees] --> H2[Load truck,<br/>write paper waybill]
  end
  subgraph HL[Haulier]
    T1[Transport,<br/>hand over waybill]
  end
  subgraph SM[Sawmill]
    S1[Receive & measure logs] --> S2[Saw: logs from many<br/>plots are mixed] --> S3[Sell boards,<br/>origin link often lost]
  end
  subgraph EX[Exporter]
    E1[Needs DDS<br/>for shipment] --> E2[E-mail sawmill for<br/>plot geolocations] --> E3{All plots<br/>found?}
    E3 -- no --> E4[Shipment blocked /<br/>sourced elsewhere]
    E3 -- yes --> E5[Compile DDS<br/>manually]
  end
  A1 --> V1 --> A2 --> H1
  H2 --> T1 --> S1
  S3 --> E1
  E2 -. "request back up<br/>the chain (days)" .-> S1
```

Problems (OP "Problem and motivation"): data split over five companies, often on paper; the link
to plots is lost when logs are mixed at the sawmill; one missing record blocks a shipment; no one
wants to hand their data to one vendor.

## 2. To-be: shared ledger with smart-contract rules

```mermaid
flowchart LR
  subgraph FO[Forest owner]
    A1[Register plot<br/>+ GeoJSON]
  end
  subgraph OR[State Forest Service / satellite oracle]
    O1[Record deforestation check]
    O2[Record permit:<br/>plots + planned m³ per plot]
  end
  subgraph H[Harvester]
    H1[Fell] --> H2[Mint log batch token<br/>volume per plot]
    H3[Offer to haulier]
  end
  subgraph HL[Haulier]
    T1[Accept] --> T2[Offer to sawmill]
  end
  subgraph SM[Sawmill]
    S1[Accept] --> S2[Transform: saw / merge / split<br/>origin plots inherited,<br/>volume out ≤ in] --> S3[Offer to exporter]
  end
  subgraph EX[Exporter]
    E1[Accept] --> E2[Trace + DDS generated<br/>from the ledger] --> E3{EUDR-ready?}
    E3 -- yes --> E4[Submit DDS]
    E3 -- no --> E5[See which plot / check<br/>fails, act on it]
  end
  subgraph SC[Smart contracts — programmed decisions]
    R1{{permit valid? plot compliant?<br/>within planned volume?}}
    R2{{both sides signed?}}
    R3{{volume balances?}}
  end
  A1 --> O1 --> O2 --> H1
  H2 --- R1
  H2 --> H3 --> T1
  T2 --> S1
  S3 --> E1
  T1 --- R2
  S2 --- R3
```

What changes: evidence is created **at each step by the party doing it**, checked automatically
(programmed decisions), and available downstream immediately; the exporter no longer chases
documents up the chain.

## 3. Use cases

```mermaid
flowchart LR
  FO([Forest owner])
  H([Harvester])
  HL([Haulier])
  SM([Sawmill])
  EX([Exporter])
  AU([Auditor])
  VMD([State Forest Service<br/>— oracle])
  SAT([Satellite service<br/>— oracle])

  subgraph System[TimberTrace]
    UC1(Register plot)
    UC2(Record deforestation check)
    UC3(Record felling permit)
    UC4(Mint log batch)
    UC5(Offer batch)
    UC6(Accept / reject offer)
    UC7(Transform: saw, merge, split)
    UC8(Trace batch to origin plots)
    UC9(Generate DDS data)
    UC10(Verify document against hash)
  end

  FO --> UC1
  SAT --> UC2
  VMD --> UC3
  H --> UC4
  H --> UC5
  HL --> UC5
  HL --> UC6
  SM --> UC6
  SM --> UC5
  SM --> UC7
  EX --> UC6
  EX --> UC8
  EX --> UC9
  AU --> UC8
  AU --> UC9
  AU --> UC10
```

## 4. Information flows (Magal & Word, lecture 2/4)

| Flow | As-is | To-be (prototype) |
|---|---|---|
| Physical (wood) | forest → truck → sawmill → export | unchanged |
| Document & data | paper waybills, permits, e-mails | documents off-chain, hashes on-chain at each handover |
| Information | reconstructed manually by the exporter | trace + DDS computed from the ledger |
| Financial | invoices between companies | out of scope (possible extension: payment on accept) |
