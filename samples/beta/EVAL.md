# Generalisation test: Project Beta (chiller)

Project Beta was written after the code was built on Project Alpha (switchgear). The answer key
(`expected.json`) was written by hand before BidBench was run on it.

## First run, no code changes (30 Nov 2026)

- Submittal compliance: **8 of 9** requirements matched the key.
  - Miss: 2.1.C "Electrical: 480 V, 3-phase, 60 Hz". The data sheet calls it "Power supply", so BidBench
    reported it as missing and flagged it for a person (it did not guess).
  - Right status for a wrong reason: 2.2.A refrigerant was marked "deviates", but because "R-514A" was read
    as 514 amperes.
- Bid leveling: **10 of 10** scope items matched the key; both leveled prices matched exactly
  (Vendor P $623,000, Vendor Q $617,000, flagged as a lower bound because the warranty is not mentioned).

## Fixes after the first run

- Numbers glued to letters (R-514A, R-134a) are no longer read as quantities.
- "Electrical", "power supply" and "electric" now mean the same thing when matching labels.

These fixes were made after seeing the answer key, so the first-run numbers above are the fair ones.
