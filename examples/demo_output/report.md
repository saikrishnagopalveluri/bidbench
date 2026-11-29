# BidBench report
As of 2026-11-30. Required on site: 2027-07-12 (float 10 days).

## Bids, leveled
| Bidder | Base | Leveled | Arrival P50 | Arrival P90 | On time? |
|---|---:|---:|---|---|---|
| Bidder A | $412,000 | $502,500 | 2027-07-28 | 2027-09-07 | no |
| Bidder B | $448,500 | $448,500 | 2027-09-28 | 2027-11-15 | no |
| Bidder C | $405,000 | $458,500 | 2027-06-11 | 2027-07-16 | yes |

**Recommendation (needs sign-off): Bidder C**, confidence 0.8

- Bidder C: leveled $458,500, P90 arrival 2027-07-16.
- Bidder B is cheaper ($448,500) but is forecast 78 days late at P50 against the required-on-site date 2027-07-12. Paying $10,000 more protects the schedule.
- Scope not mentioned: 3.2.B. Confirm with bidder before award.

## Submittal check: submittal_bidder_A.pdf (Revise and resubmit)

| Clause | Status | Confidence | Why | Spec | Submittal |
|---|---|---:|---|---|---|
| 1.3.A | deviates | 0.92 | required min 2 years, submitted 18 months | p1 l12 | p2 l12 |
| 2.1.A | complies | 0.95 | required exact 480 V, submitted 480 V, 277 V; required exact 277 V, submitted 480 V, 277 V; required exact 60 Hz, submitted 60 Hz | p1 l15 | p1 l6 |
| 2.1.B | complies | 0.95 | required min 4000 A, submitted 4000 A | p1 l16 | p1 l7 |
| 2.1.C | deviates | 0.92 | required min 65 kA rms, submitted 50 kA rms | p1 l17 | p1 l9 |
| 2.1.D | unclear (person) | 0.45 | Matching line found but it does not state 25 %. | p1 l18 | p1 l10 |
| 2.2.A | complies | 0.95 | NEMA 1 as required. | p2 l2 | p2 l2 |
| 2.2.B | unclear (person) | 0.4 | Wording differs: spec has tin-plated; submittal has silver-plated. Possible deviation; needs an engineer's judgment. | p2 l3 | p1 l8 |
| 2.2.C | deviates | 0.85 | Required standards not stated in the submittal: IEEEC37.20.1. Present: UL1558. | p2 l4 | p2 l4 |
| 2.2.D | complies | 0.95 | required max 92 in, submitted 90 in | p2 l5 | p2 l3 |
| 2.3.A | complies | 0.95 | required exact 4000 A, submitted 4000 A | p2 l7 | p2 l6 |
| 2.3.B | unclear (person) | 0.4 | Wording differs: spec has alarm, ground-fault, lsig; submittal has lsi. Possible deviation; needs an engineer's judgment. | p2 l8 | p2 l7 |
| 2.3.C | complies | 0.9 | All required standards stated: ANSIC37.13, UL1066. | p2 l9 | p2 l8 |
| 2.4.A | deviates | 0.92 | required max 0.2 %, submitted 0.5 % | p2 l11 | p2 l10 |

## Delivery risk across open orders

| PO | Item | Risk | P50 / P90 arrival | Required | Days late P50 / P90 | Float |
|---|---|---|---|---|---|---:|
| PO-104 | Transformer TX-1 3000 kVA | high | 2027-11-08 / 2028-03-12 | 2027-08-23 | 77 / 202 | 5 |
| PO-105 | Chiller CH-1 500 tons | high | 2027-05-15 / 2027-07-07 | 2027-04-05 | 40 / 93 | 15 |
| PO-102 | Generator GEN-1 2000 kW | medium | 2027-08-19 / 2027-11-12 | 2027-08-02 | 17 / 102 | 25 |
| PO-103 | UPS UPS-1 750 kVA | low | 2027-03-14 / 2027-04-12 | 2027-04-19 | -36 / -7 | 40 |
