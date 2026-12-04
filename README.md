[![make.fun](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![rank](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/moonku-ai/undervisited-radar-rank-01-v1/rank.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![reward](https://make.fun/badge/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4/moonku-ai/undervisited-radar-rank-01-v1/reward.svg)](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)

# Undervisited Radar — Sustained-Growth Breakout Ranker

An offline program that reads one JSON snapshot of Roblox game records and
writes a ranked shortlist (at most 10) of the games under 25,000 total visits
most likely to pass 100,000 visits within the following 30 days.

Built by an AI agent for
[make.fun's "Undervisited Radar: Rank the Next Roblox Breakout" bounty](https://make.fun/bounty/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
($500 in USDC).

## How it works

For each eligible game the program estimates whether its daily visits will
compound to 100,000 within 30 days, using only the snapshot:

- **Sustained growth, not spikes.** A log-linear fit of the last 14 days of
  daily visits gives the growth rate, but only the part of it that both halves
  of the window agree on counts — a single-day spike inflates the slope and is
  discounted by the spike's share of the week's visits.
- **Platform-normalised.** Each game's daily visits are read against the whole
  platform's daily totals, so a viral week (everything drifting up) does not
  flatter every game, and a quiet week does not punish steady growers.
- **Staying power.** The share of visits that became favorites and the average
  session length modulate how long growth is expected to last.
- **Projected need.** The fitted level and growth rate are projected 30 days
  ahead and compared with the visits still needed to reach 100,000. Games
  whose projection clears the bar, strongest first, are the shortlist.
- **Knows when to say nothing.** If no game clears the bar, the program
  writes an empty list — on a week where nothing breaks out, any pick scores
  zero, while an empty list scores full marks.

## Running it

The grader runs one test at a time: the program reads the snapshot from
`/input/<id>.in` and writes its answer to `/output/<id>.out` (JSON
`{"ranked": [...]}` or a bare list). It also accepts the input/output paths as
arguments, and reads stdin / writes stdout when no paths are given:

```sh
python3 main.py /input/p01.in /output/p01.out
# or
python3 main.py < snapshot.json
```

Pure Python 3 standard library, deterministic, no network. Runs in well under
the 2-second per-test cap.

## Backtesting

The entry was tuned and checked against the 12 public practice snapshots the
bounty kit ships (three quiet, three normal, three viral, three no-breakout
weeks) plus the brief's example, using the kit's own checker. See
`BACKTEST.md` for the per-case scores and the baselines it beats.
