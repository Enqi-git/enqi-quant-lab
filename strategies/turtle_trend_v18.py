"""v18 | Donchian breakout, EMA exit, optional second tranche.

generate_signals(bars, {}) reproduces the v17 default signal stream.
Use {"leg": 2} for the confirmation stream. A single +/-1 stream cannot
size orders. Run this file directly for a cash-account comparison, e.g.

python strategies/turtle_trend_v18.py data/ETHUSDT_4h.csv
python strategies/turtle_trend_v18.py --rolling tmp/long4h_ETHUSDT.json

Only pass closed bars to the signal function. The CLI drops the last row
unless --last-closed is supplied. Orders fill at the NEXT open.
"""
import numpy as np


def _latest(mask):
    return np.maximum.accumulate(np.where(mask, np.arange(len(mask)), -1))


def _first(event, reset):
    """First event after a reset, or the first event in the history."""
    previous = np.r_[-1, _latest(event)[:-1]]
    return event & (previous <= _latest(reset))


def _streams(bars, params, first=0):
    n = len(bars)
    k = int(params.get("entry_n", 20))
    period = int(params.get("ema_len", 200))
    if k < 5 or period < 10:
        raise ValueError("Require entry_n >= 5 and ema_len >= 10")
    # Preserve the v17 warmup for direct comparisons. For rolling checks
    # compute EMA on all history but suppress orders before the first open.
    first = max(first, max(k, period) + 1)
    if n <= first:
        return np.zeros(n, dtype=int), np.zeros(n, dtype=int)

    c = np.array([b["close"] for b in bars], dtype=float)
    h = np.array([b["high"] for b in bars], dtype=float)
    if not (np.isfinite([c, h]).all() and np.all((c > 0) & (h >= c))):
        raise ValueError("Expected finite prices with high >= close > 0")
    ema = c.copy()
    alpha = 2.0 / (period + 1)
    for i in range(1, n):
        ema[i] = ema[i - 1] + alpha * (c[i] - ema[i - 1])

    # The row ending at t-1 is paired with close[t].
    upper = np.lib.stride_tricks.sliding_window_view(h[:-1], k).max(axis=1)
    breakout = c > ema
    breakout[k:] &= c[k:] > upper
    breakout[:first] = False
    below = c < ema
    buy = _first(breakout, below)
    start = _latest(buy)
    sell = _first(below, buy) & (start >= 0)

    # A later close must beat BOTH the prior channel and the first
    # breakout bar's high. Never index -1 before the first signal.
    ref = np.maximum(start, 0)
    confirm = breakout & (start >= 0) & ~buy & (c > h[ref])
    add = _first(confirm, below)
    reduce = below.copy()
    if params.get("trim", False):
        # Optional comparison only. Sell the added units once the cushion
        # above EMA halves relative to the first signal. No re-add this cycle.
        reduce |= (c - ema) <= 0.5 * (c[ref] - ema[ref])
    cut = _first(reduce & ~add, add) & (_latest(add) >= 0)
    return np.where(sell, -1, buy), np.where(cut, -1, add)


def generate_signals(bars, params=None) -> list[int]:
    """Return one independent order stream. 0 is no action, -1 exits."""
    p = params or {}
    leg = p.get("leg", 1)
    if leg not in (1, 2):
        raise ValueError("leg must be 1 (base) or 2 (add)")
    return _streams(bars, p)[leg - 1].tolist()


def replay(bars, mode="staged", *, warmup=0, fee=0.001, slip=0.0005):
    """Isolated execution model. No leverage, rebalancing or external stops.

    Modes: full (v17), half (no add), staged (one add), trim (one add
    and optional early sale of that tranche). All sleeve sizes are cash
    budgets including fees. A final open trade is marked, not liquidated.
    """
    if mode not in ("full", "half", "staged", "trim"):
        raise ValueError("Unknown mode")
    if not (0 <= warmup < len(bars) and 0 <= fee < 1 and 0 <= slip < 1):
        raise ValueError("Invalid warmup or costs")
    base, extra = _streams(bars, {"trim": mode == "trim"}, first=warmup - 1)
    cash, core, added = 1000.0, 0.0, 0.0
    equity, fills, exposure = [cash], [], []
    for i in range(warmup, len(bars)):
        o, c = float(bars[i]["open"]), float(bars[i]["close"])
        if not np.isfinite(o) or o <= 0:
            raise ValueError("Expected a finite positive open")
        a, b = (base[i - 1], extra[i - 1]) if i else (0, 0)
        # Only the execution model tracks actual cash and units. Exit wins.
        if a == -1 and core > 0:
            gross = (core + added) * o * (1 - slip)
            cash += gross * (1 - fee)
            core = added = 0.0
            fills.append((i, "exit", gross * fee))
        elif b == -1 and added > 0:
            gross = added * o * (1 - slip)
            cash += gross * (1 - fee)
            added = 0.0
            fills.append((i, "trim", gross * fee))
        elif a == 1 and core == 0:
            budget = cash if mode == "full" else cash / 2
            core = budget * (1 - fee) / (o * (1 + slip))
            cash -= budget
            fills.append((i, "buy", budget * fee))
        elif b == 1 and mode in ("staged", "trim") and core > 0 and added == 0:
            added = cash * (1 - fee) / (o * (1 + slip))
            fills.append((i, "add", cash * fee))
            cash = 0.0
        equity.append(cash + (core + added) * c)
        exposure.append((core + added) * c / equity[-1])
    return np.array(equity), fills, np.array(exposure)


def _read(path):
    """CSV or JSON records, including Binance-style arrays. Require 4h bars."""
    import csv
    import json
    with open(path, encoding="utf-8-sig", newline="") as src:
        if path.lower().endswith(".csv"):
            rows = list(csv.DictReader(src))
        else:
            rows = json.load(src)
            if isinstance(rows, dict):
                rows = rows.get("bars", rows.get("data"))
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected nonempty CSV, JSON array, bars or data")
    bars = []
    for row in rows:
        if isinstance(row, dict):
            ts = next((row[k] for k in ("ts", "open_time", "openTime", "timestamp")
                       if k in row), None)
            if ts is None:
                raise ValueError("Missing Unix open timestamp")
            values = [row[k] for k in ("open", "high", "low", "close")]
        else:
            ts, *values = row[:5]
        ts = int(ts)
        if ts >= 10**12:
            ts //= 1000
        o, h, low, c = map(float, values)
        if not (np.isfinite([o, h, low, c]).all() and 0 < low <= min(o, c) <= max(o, c) <= h):
            raise ValueError(f"Bad prices at {ts}")
        if bars and ts - bars[-1]["ts"] != 14400:
            raise ValueError(f"Gap, duplicate or non-4h spacing at {ts}")
        bars.append(dict(ts=ts, open=o, high=h, low=low, close=c))
    return bars


def _dd(curve):
    return 100 * np.max(1.0 - curve / np.maximum.accumulate(curve))


def _main():
    import argparse
    import glob
    parser = argparse.ArgumentParser(description="Compare v17 and v18 cash allocations")
    parser.add_argument("files", nargs="+", help="4h CSV/JSON paths or globs")
    parser.add_argument("--last-closed", action="store_true", help="Keep a confirmed closed last bar")
    parser.add_argument("--rolling", action="store_true", help="900 warmup, complete 400-bar blocks")
    parser.add_argument("--double-cost", action="store_true")
    args = parser.parse_args()
    paths = sorted({path for group in args.files for path in glob.glob(group)})
    if not paths:
        parser.error("No files matched")
    warmup = 900 if args.rolling else 0
    factor = 2 if args.double_cost else 1
    for path in paths:
        bars = _read(path)
        if not args.last_closed:
            bars = bars[:-1]
        if args.rolling:
            count = (len(bars) - warmup) // 400
            if count < 1:
                parser.error("Need >= 1300 closed bars for a complete rolling window")
            bars = bars[:warmup + count * 400]
        if len(bars) < 203:
            parser.error("Need >= 203 closed bars")
        step = 400 if args.rolling else len(bars)
        mark = np.array([bars[warmup]["open"]] + [r["close"] for r in bars[warmup:]])
        rising = mark[step::step] > mark[:-step:step]
        print(path, "scored bars", len(mark) - 1, "last open ts", bars[-1]["ts"])
        print("mode     net%     DD%   rounds adds trims  win/all active  meanEx  worstDD  fees")
        for mode in ("full", "half", "staged", "trim"):
            eq, fills, frac = replay(bars, mode, warmup=warmup,
                                     fee=.001 * factor, slip=.0005 * factor)
            excess, dd, active = [], [], []
            for i in range(0, len(eq) - 1, step):
                j = i + step
                excess.append(100 * (eq[j] / eq[i] - mark[j] / mark[i]))
                dd.append(_dd(eq[i:j + 1]))
                active.append(bool(frac[i:j].any() or (i and frac[i - 1] > 0)))
            kinds = [x[1] for x in fills]
            print(f"{mode:7} {100*(eq[-1]/eq[0]-1):6.2f} {_dd(eq):7.2f}"
                  f" {kinds.count('exit'):7} {kinds.count('add'):4} {kinds.count('trim'):5}"
                  f" {sum(x>0 for x in excess):4}/{len(dd):<3} {sum(active):5}"
                  f" {np.mean(excess):7.2f} {max(dd):8.2f} {sum(x[2] for x in fills):6.2f}")

            if args.rolling:
                excess = np.asarray(excess)
                active_ex = excess[active]
                flat_ex = excess[~np.asarray(active)]
                up_ex = excess[rising]
                active_mean = f"{active_ex.mean():+.2f}" if active_ex.size else "NA"
                ex_best = f"{np.mean(sorted(excess)[:-1]):+.2f}" if len(dd) > 1 else "NA"
                up_mean = f"{up_ex.mean():+.2f}" if up_ex.size else "NA"
                print(f"  active wins {sum(active_ex > 0)}/{active_ex.size},"
                      f" active mean excess {active_mean} pp,"
                      f" mean excess excluding best {ex_best} pp")
                print(f"  wins while flat {sum(flat_ex > 0)}/{flat_ex.size},"
                      f" wins in rising markets {sum(up_ex > 0)}/{up_ex.size},"
                      f" rising-market mean excess {up_mean} pp")


if __name__ == "__main__":
    _main()
