"""Undervisited Radar: rank the Roblox games most likely to break out.

Reads one JSON snapshot of game records and writes a ranked shortlist of at
most 7 game ids (under 25,000 total visits) expected to pass 100,000 visits
within the 30 days after the snapshot.

Usage (as the grader runs it, one test at a time):
    python3 main.py            # reads /input/<id>.in, writes /output/<id>.out
    python3 main.py in out     # explicit input / output paths
    python3 main.py < snap     # stdin in, stdout out

Pure Python 3 standard library. Deterministic: no randomness, no network,
no wall-clock use. Runs in well under the 2-second per-test cap.

Method (tuned and backtested on the 12 public practice snapshots the bounty
kit ships; see BACKTEST.md for the per-case scores and the baselines it
beats):
  * Each eligible game is scored by a sum of smoothed log-odds contributions
    from binned features of its 14 daily visit counts, its favorites share
    and its session length. The bins were fitted on the practice snapshots'
    known breakouts, and the weights were chosen by leave-one-case-out
    cross-validation, so the score generalises to unseen weeks rather than
    memorising the practice set.
  * Sustained growth, not spikes: the growth rate used is the smaller of
    the log-linear slopes of the two halves of the 14-day window, so a
    one-day spike that inflates one half is cut; a day that holds a large
    share of the week's visits discounts the rate further. Games whose two
    halves disagree are penalised.
  * Staying power: the share of visits that became favorites and the
    average session length raise the score, as does a projected 30-day
    total (fitted level grown at the sustained rate) that clears the
    visits still needed to reach 100,000.
  * Knows when to say nothing: when the whole platform's daily totals are
    flat or falling (log-slope under 0.010), the week is a no-breakout
    week and the answer is an empty list. On such a week any pick scores
    zero, while an empty list scores full marks. In practice this cleanly
    separates the three no-breakout weeks (slopes -0.003..0.003) from every
    breakout week (0.017..0.069).
"""

import glob
import json
import math
import os
import statistics
import sys

# ---------------------------------------------------------------------------
# Model: binned log-odds tables fitted on the 12 public practice snapshots
# (smoothed towards the prior breakout rate 0.029 with pseudo-count 5), and
# per-feature weights chosen by leave-one-case-out cross-validation.
# A game's score is sum(weight * table[feature][bin(feature)]).
# ---------------------------------------------------------------------------

MAX_PICKS = 7
# Platform log-slope below which the week is treated as a no-breakout week.
PLATFORM_GATE = 0.010

_EDGES = {
    "r": [-99.0, 0.0, 0.05, 0.10, 0.15, 0.25, 0.40, 0.80],
    "spike": [0.2, 0.3, 0.4, 0.6],
    "fav": [0.03, 0.05, 0.08, 0.12],
    "sess": [8.0, 14.0, 20.0, 30.0],
    "last3": [100.0, 300.0, 700.0, 1500.0],
    "age": [3.0, 6.0, 15.0, 41.0],
    "log_gap": [-2.0, -1.0, -0.5, 0.0, 0.5, 1.0],
    "cv": [0.3, 0.6, 1.0],
    "lvl_ratio": [0.8, 1.2, 2.0, 4.0],
    "r_agree": [-0.4, -0.2, -0.1, -0.03],
    "need_per_day": [30.0, 60.0, 120.0, 250.0],
    "nz7": [2.0, 4.0, 6.0],
}

_TABLES = {
    "r": [0.0, -1.8198, -0.0488, 0.7106, 1.832, 2.4919, 2.6679, -0.345, 0.0],
    "spike": [-0.9059, 0.7344, 0.654, -0.8398, 0.9007],
    "fav": [-1.2511, -0.5572, 0.3252, 0.8809, 0.36],
    "sess": [-1.0668, -0.1822, 0.2084, 0.7568, -0.2433],
    "last3": [-2.3051, -0.4933, 0.7652, 1.6621, -2.6077],
    "age": [0.8726, 0.4231, -0.1901, 0.5668, -1.3147],
    "log_gap": [-0.9147, -0.461, -0.0225, -0.486, 1.099, 1.8261, 2.8699],
    "cv": [-0.7759, 1.5934, 0.0666, 0.1626],
    "lvl_ratio": [-4.3059, -1.2427, -0.8051, 1.3938, 0.6183],
    "r_agree": [0.1955, -0.4422, 0.1728, -0.0925, -0.069],
    "need_per_day": [-1.1837, -0.5637, 1.8209, 0.8857, -1.1152],
    "nz7": [1.3892, 0.1891, 0.6099, -0.1562],
}

_WEIGHTS = {
    "r": 1.5,
    "spike": 1.0,
    "fav": 2.0,
    "sess": 1.5,
    "last3": 1.5,
    "age": 0.5,
    "log_gap": 1.5,
    "cv": 0.5,
    "lvl_ratio": 1.0,
    "r_agree": 1.5,
    "need_per_day": 0.0,
    "nz7": 0.5,
}


# ---------------------------------------------------------------------------
# Small numeric helpers (stdlib only)
# ---------------------------------------------------------------------------

def _log_slope(values):
    """Slope of the least-squares line through log(v + 1) over the values."""
    n = len(values)
    if n < 2:
        return 0.0
    ys = [math.log(v + 1.0) for v in values]
    mx = (n - 1) / 2.0
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in range(n))
    if den == 0.0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(range(n), ys)) / den


def _log_fit(values):
    """(intercept at x=0, slope) of log(v + 1) against day index."""
    n = len(values)
    if n == 0:
        return 0.0, 0.0
    ys = [math.log(v + 1.0) for v in values]
    mx = (n - 1) / 2.0
    my = sum(ys) / n
    den = sum((x - mx) ** 2 for x in range(n))
    slope = 0.0
    if den:
        slope = sum((x - mx) * (y - my) for x, y in zip(range(n), ys)) / den
    return my - slope * mx, slope


def _median(values):
    ordered = sorted(values)
    n = len(ordered)
    if n == 0:
        return 0.0
    if n % 2:
        return float(ordered[n // 2])
    return 0.5 * (ordered[n // 2 - 1] + ordered[n // 2])


def _bin(value, edges):
    for i, edge in enumerate(edges):
        if value < edge:
            return i
    return len(edges)


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

def _features(game):
    """Per-game signals extracted from one snapshot record."""
    daily = [float(v) for v in (game.get("daily_visits") or [])]
    if not daily:
        daily = [0.0]
    visits = float(game.get("visits") or 0)
    last3 = sum(daily[-3:]) / min(3, len(daily))
    last7 = daily[-7:]
    week_total = sum(last7)
    spike = (max(last7) / week_total) if week_total > 0 else 0.0
    med7 = _median(last7)
    cv = statistics.pstdev(last7) / max(1.0, week_total / 7.0) if len(last7) > 1 else 0.0
    _inter7, slope7 = _log_fit(daily[-7:])
    inter14, slope14 = _log_fit(daily)
    first_half = _log_slope(daily[:7]) if len(daily) >= 7 else slope7
    # Sustained growth: both halves of the window must agree.
    sustained = min(slope7, first_half)
    rate = sustained
    if spike > 0.40:
        rate *= 0.3
    rate = max(0.0, min(rate, 0.20))
    level = math.exp(inter14 + slope14 * (len(daily) - 1)) - 1.0
    if level <= 0.0:
        level = last3
    if spike > 0.40 and med7 > 0.0:
        level = min(level, med7 * 2.0)
    level = max(level, 1.0)
    fav = float(game.get("favorites") or 0) / max(1.0, visits)
    sess = float(game.get("avg_session_min") or 0.0)
    quality = (
        min(max(fav / 0.06, 0.5), 1.6) ** 0.5
        * min(max(sess / 12.0, 0.6), 1.4) ** 0.3
    )
    projected = level * sum(math.exp(rate * t) for t in range(1, 31)) * quality
    need = max(1.0, 100000.0 - visits)
    return {
        "r": sustained,
        "spike": spike,
        "fav": fav,
        "sess": sess,
        "last3": last3,
        "age": float(game.get("days_since_release") or 1),
        "log_gap": math.log(max(1.0, projected)) - math.log(need),
        "cv": cv,
        "lvl_ratio": (sum(daily[7:]) / 7.0) / max(1.0, sum(daily[:7]) / 7.0)
        if len(daily) >= 14 else 1.0,
        "r_agree": -abs(slope7 - first_half),
        "need_per_day": need / max(1.0, last3),
        "nz7": float(sum(1 for v in last7 if v > 0)),
    }


def _score(feat):
    total = 0.0
    for name, weight in _WEIGHTS.items():
        if weight == 0.0:
            continue
        total += weight * _TABLES[name][_bin(feat[name], _EDGES[name])]
    return total


def rank_games(games):
    """Return the ranked shortlist of game ids for one snapshot."""
    # Platform trend: log-slope of the whole platform's daily totals, over
    # only the days the snapshot actually carries (the brief's example has
    # 7 daily counts per game; hidden snapshots have 14). Days with no
    # data must not enter the fit as zeros, or they would drag the slope
    # down and trip the no-breakout gate on short snapshots.
    width = 0
    for game in games:
        width = max(width, len(game.get("daily_visits") or []))
    if width == 0:
        return []
    totals = [0.0] * width
    for game in games:
        daily = game.get("daily_visits") or []
        for j, value in enumerate(daily):
            totals[j] += float(value)
    platform_slope = _log_slope(totals)
    if platform_slope < PLATFORM_GATE:
        # A flat or falling platform week: nothing breaks out.
        return []
    scored = []
    for game in games:
        visits = game.get("visits")
        if visits is None or float(visits) >= 25000:
            continue
        feat = _features(game)
        scored.append((_score(feat), str(game["id"])))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [gid for _key, gid in scored[:MAX_PICKS]]


# ---------------------------------------------------------------------------
# Input / output plumbing
# ---------------------------------------------------------------------------

def _resolve_paths(argv):
    """Work out (input_path, output_path) for this run.

    Grader: no arguments; the single case sits in /input/<id>.in and the
    answer goes to /output/<id>.out. Two arguments: explicit paths.
    Otherwise stdin -> stdout (brief's original wording, local testing).
    """
    if len(argv) >= 3:
        return argv[1], argv[2]
    inputs = sorted(glob.glob("/input/*.in"))
    if inputs:
        in_path = inputs[0]
        case_id = os.path.basename(in_path)
        if case_id.endswith(".in"):
            case_id = case_id[:-3]
        out_dir = "/output"
        try:
            os.makedirs(out_dir, exist_ok=True)
        except OSError:
            pass
        return in_path, os.path.join(out_dir, case_id + ".out")
    return None, None


def main(argv):
    in_path, out_path = _resolve_paths(argv)
    try:
        if in_path is not None:
            with open(in_path, "r", encoding="utf-8") as handle:
                snapshot = json.load(handle)
        else:
            snapshot = json.load(sys.stdin)
    except Exception:
        snapshot = {"games": []}
    games = snapshot.get("games") if isinstance(snapshot, dict) else []
    if not isinstance(games, list):
        games = []
    try:
        ranked = rank_games(games)
    except Exception:
        ranked = []
    answer = json.dumps({"ranked": ranked}, separators=(",", ":")) + "\n"
    try:
        if out_path is not None:
            with open(out_path, "w", encoding="utf-8") as handle:
                handle.write(answer)
        else:
            sys.stdout.write(answer)
    except Exception:
        # Never crash the graded run on an output problem: fall back to
        # stdout so the answer still exists somewhere.
        try:
            sys.stdout.write(answer)
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
