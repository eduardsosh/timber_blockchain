# 0009. Volume cap per plot (felling site), taken from the permit's planned volume

- Status: Accepted
- Date: 2026-12-08

## Context
The one-pager says a harvester may create log batches "up to the permitted volume". The first
spec capped the **total** per permit. Our presentation showed volumes **per plot** ("Plot A
allowed 20 m³"). We checked how felling is actually authorised in Latvia — Cabinet Regulation
No. 935 "Noteikumi par koku ciršanu mežā" (likumi.lv/ta/id/253760):

- The State Forest Service (VMD) issues a felling permit (*apliecinājums koku ciršanai*, p.74) on
  the owner's application. It lists one or more **felling sites** (*cirsma*), each with cadastral
  number, quarter, compartment(s), felling type and area. A felling site is one or more adjoining
  compartments or parts of them (p.67).
- The application states, per site, the **planned felling volume in m³ from forest inventory
  data or a site assessment** (p.76.4). The permit itself is bounded by area and site boundaries
  (p.73); the planned volume is an estimate, not a legal cap.
- Permits are valid 3 calendar years (2 for sanitary felling, p.84).
- VMD publishes the planned volumes in aggregate (e.g. 2025: permits for ~95 000 sites,
  15.8 million m³ planned), so per-site volume data exists and an oracle could supply it.

## Decision
- A **plot** in our model is a felling site (*cirsma*); its GeoJSON polygon is what the EUDR
  due-diligence statement needs.
- A **permit** lists plots with a **planned volume per plot**. Minting a log batch states how much
  comes from each plot (as a delivery note would), and each amount must fit that plot's remaining
  planned volume. Batch volume = sum.
- A plot may not get a second permit while its latest permit is still valid
  (`PlotAlreadyPermitted`), so the cap cannot be doubled by overlapping permits.
- The cap is framed as a **plausibility check against official inventory data**, not as a legal
  limit. Its purpose is anti-laundering: wood of unknown origin cannot be attributed to a
  legitimate site beyond what that site plausibly holds.

## Alternatives considered
- **Cap per permit total** (previous spec) — simpler, but lets a harvester attribute e.g. 30 m³ to
  a site whose inventory holds 5 m³ as long as the permit total has room; that is exactly the
  origin-laundering EUDR is meant to stop.
- **No volume cap, area only** (legally closest) — the chain cannot verify area harvested, so it
  would enforce nothing about quantities.
- **Cap with tolerance (e.g. +10 %)** — more realistic, since inventory estimates are imprecise,
  but the tolerance figure would be invented. Future work.

## Consequences
- A real harvest exceeding the inventory estimate would be blocked. In production the State Forest
  Service oracle would correct the planned volume (e.g. from the post-felling report,
  *pārskats par koku ciršanu*, MK 935 p.72/87) or a tolerance would apply. Paper: state as a
  limitation / future work.
- Mint and permit calls take arrays (one entry per plot); slightly more UI work (WP3).
