# Backtest — Undervisited Radar v1

Model: sum of smoothed log-odds contributions from binned per-game
features (sustained log-growth of both 14-day halves, spike share,
favorites share, session length, recent level, age, projected 30-day
total vs visits still needed, level ratio, half-agreement, nonzero days),
weights chosen by leave-one-case-out (LOCO) cross-validation on the 12
practice snapshots. A platform log-slope gate (< 0.010) outputs an empty
list on no-breakout weeks. At most 7 picks.

Checker: the kit's own `node examples/reference/checker/pack/main.ts`
(score, bar 0.4 for practice, 1.0 for the brief's example).

## Dev results (final main.py, kit checker)

| case | kind | breakouts | score | bar | pass | points |
|------|------|-----------|-------|-----|------|--------|
| ex1  | brief example | 1 | 1.0000 | 1.0 | yes | 4 |
| p01  | quiet | 2 | 0.2163 | 0.4 | no  | 0 |
| p02  | quiet | 2 | 0.2749 | 0.4 | no  | 0 |
| p03  | quiet | 3 | 0.4123 | 0.4 | yes | 8 |
| p04  | normal | 5 | 0.5039 | 0.4 | yes | 8 |
| p05  | normal | 4 | 0.4483 | 0.4 | yes | 8 |
| p06  | normal | 7 | 0.5667 | 0.4 | yes | 8 |
| p07  | viral | 15 | 0.5072 | 0.4 | yes | 8 |
| p08  | viral | 14 | 0.7273 | 0.4 | yes | 8 |
| p09  | viral | 16 | 0.7223 | 0.4 | yes | 8 |
| p10  | no-breakout | 0 | 1.0000 | 0.4 | yes | 8 |
| p11  | no-breakout | 0 | 1.0000 | 0.4 | yes | 8 |
| p12  | no-breakout | 0 | 1.0000 | 0.4 | yes | 8 |

Dev total: **84 / 100 points** (11 of 13 cases pass at bar 0.4; ex1 passes
at 1.0 with exactly `["g114"]`; p01/p02 still clear the 0.2 bar).

Honest generalisation estimate (LOCO: each case scored by tables fitted
without it): total checker score **7.35 / 12**, bars cleared 12/12 at 0.2,
10/12 at 0.4, 5/12 at 0.6. The in-sample table above (84 pts) is mildly
optimistic; the LOCO numbers are the ones to expect on hidden weeks.

## Baselines (same 12 practice cases, total checker score, max 12)

| baseline | total | passes at 0.4 |
|----------|-------|---------------|
| rank by last-3-days visits | 0.51 | 0 |
| rank by last-7-days log-slope | 0.96 | 0 |
| rank by total visits | 0.55 | 0 |
| rank by last-day visits | 0.77 | 0 |
| projection-ratio model (first attempt) | 2.40 | 1 |
| **v1 binned log-odds model (LOCO)** | **7.35** | **10** |

## Notes

- Naive "rank by recent visits/growth" fails because the top recent
  games are almost always single-spike games that fade; breakouts have
  modest recent levels (last-3-days ~300–1,500) with sustained slopes
  0.05–0.25/day and low spike share (0.17–0.35).
- New launches (age 1–5) are near-lotteries: breakout and non-breakout
  launches look identical in the snapshot (e.g. p02 g245 vs g86814), so
  the model does not chase them; a few still enter via high favorites
  share / session length.
- A few breakouts are flat at the snapshot and only start rising in the
  30 days after it (e.g. p03 g81621, p04 g11256) — nothing in the
  snapshot shows them; they are accepted losses.
- Runtime 0.18–0.60 s per case (cap 2 s); two runs write identical bytes.
