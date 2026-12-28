"""Fixed-parameter 4h validation. Requires the standard library and NumPy.

Example from the repo root:
python scripts/rolling_v12.py data/*USDT_4h.csv --warmup 700 --window 300
Defaults discard the last potentially unfinished candle. No network or orders.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from strategies.regime_hybrid_v12_causal import generate_signals


def read_bars(path, last_closed=False, reserve=0):
    """Read the repository CSV format, with Unix seconds at bar open."""
    with Path(path).open(encoding="utf-8-sig", newline="") as src:
        rows = list(csv.DictReader(src))
    cut = reserve + int(not last_closed)
    if cut:
        rows = rows[:-cut]
    if not rows:
        raise ValueError(f"{path}: no usable bars")
    bars = []
    for row in rows:
        ts = int(row["ts"])
        if ts % 14400 or (bars and ts - bars[-1]["ts"] != 14400):
            raise ValueError(f"{path}: check 4h alignment, order, gaps or duplicates at {ts}")
        o, h, l, c = (float(row[k]) for k in ("open", "high", "low", "close"))
        if not (np.isfinite([o, h, l, c]).all() and 0 < l <= min(o, c) <= max(o, c) <= h):
            raise ValueError(f"{path}: invalid OHLC at {ts}")
        bars.append(dict(ts=ts, open=o, high=h, low=l, close=c))
    return bars


def replay(bars, signals, start, fee=.001, slip=.0005, stop=.03, target=.08):
    """One account across folds. Use the last warmup signal at the first open."""
    if not 1 <= start < len(bars) or len(signals) != len(bars):
        raise ValueError("Check starting index and signal count")
    cash, units = 1000.0, 0.0
    equity = [cash]
    exposed, trades, costs = [], [], []
    for i in range(start, len(bars)):
        bar = bars[i]
        o, h, l, c = (bar[k] for k in ("open", "high", "low", "close"))
        order = signals[i - 1]
        paid = 0.0
        if order == 1 and not units:
            buy_i, capital = i, cash
            buy_px = o * (1 + slip)
            paid = cash * fee
            units = (cash - paid) / buy_px
            cash = 0.0
        price, reason = None, None
        if units:
            floor, cap = buy_px * (1 - stop), buy_px * (1 + target)
            if order == -1:
                price, reason = o, "signal"
            elif stop and o <= floor:
                price, reason = o, "gap_stop"
            elif target and o >= cap:
                price, reason = cap, "gap_target"
            elif stop and l <= floor:  # conservative when both touched
                price, reason = floor, "stop"
            elif target and h >= cap:
                price, reason = cap, "target"
        exposed.append(bool(units) and (price is None or reason in ("stop", "target")))
        if price is not None:
            gross = units * price * (1 - slip)
            paid += gross * fee
            cash, units = gross * (1 - fee), 0.0
            trades.append(dict(buy_i=buy_i, sell_i=i, buy_ts=bars[buy_i]["ts"],
                               sell_ts=bar["ts"], reason=reason,
                               fees=capital * fee + gross * fee,
                               net_pct=100 * (cash / capital - 1)))
        equity.append(cash + units * c)
        costs.append(paid)
    return np.array(equity), np.array(exposed), np.array(costs), trades, bool(units)


def validate(bars, warmup=700, window=300, params=None, fee=.001, slip=.0005,
             stop=.03, target=.08):
    if window < 1 or not 201 <= warmup < len(bars):
        raise ValueError("Need window >= 1 and 201 <= warmup < usable rows")
    if not (0 <= fee < 1 and 0 <= slip < 1 and 0 <= stop < 1 and
            0 <= target and np.isfinite(target)):
        raise ValueError("Check fractional fee/slippage and risk settings")
    signals = generate_signals(bars, params or {})
    eq, exposure, fees, trades, is_open = replay(
        bars, signals, warmup, fee, slip, stop, target)
    # Use consecutive close marks for both account and benchmark across folds.
    # A trade spanning two folds is counted once, at exit.
    marks = np.array([bars[warmup]["open"]] + [b["close"] for b in bars[warmup:]])
    exits = np.array([t["sell_i"] - warmup for t in trades], dtype=int)
    pnl = np.array([t["net_pct"] for t in trades])

    def metrics(a, z):
        curve = eq[a:z + 1]
        net = 100 * (curve[-1] / curve[0] - 1)
        bh = 100 * (marks[z] / marks[a] - 1)
        left, right = np.searchsorted(exits, [a, z])
        closed = pnl[left:right]
        return dict(start_ts=bars[warmup + a]["ts"], end_ts_exclusive=bars[warmup + z - 1]["ts"] + 14400,
                    bars=z - a, net_pct=float(net), hold_pct=float(bh), excess_pp=float(net - bh),
                    max_dd_pct=float(100 * np.max(1 - curve / np.maximum.accumulate(curve))),
                    exposed_bar_pct=float(100 * exposure[a:z].mean()),
                    fees=float(fees[a:z].sum()), round_trips=len(closed),
                    net_win_pct=float(100 * (closed > 0).mean()) if len(closed) else None)

    length = len(eq) - 1
    folds = [metrics(i, min(length, i + window)) for i in range(0, length, window)]
    complete = [f for f in folds if f["bars"] == window]
    excess = [f["excess_pp"] for f in complete]
    return dict(total=metrics(0, length), ending_equity=float(eq[-1]), open_position=is_open,
                last_signal=signals[-1], complete_folds=len(complete),
                flat_folds=sum(f["exposed_bar_pct"] == 0 for f in complete),
                median_complete_excess_pp=float(np.median(excess)) if excess else None,
                worst_complete_dd_pct=max((f["max_dd_pct"] for f in complete), default=None),
                folds=folds, trades=trades)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--warmup", type=int, default=700)
    parser.add_argument("--window", type=int, default=300)
    parser.add_argument("--reserve", type=int, default=0, help="exclude this many trailing closed bars")
    parser.add_argument("--last-closed", action="store_true", help="input ends with a confirmed closed bar")
    parser.add_argument("--trail-atr", type=float, default=0.0)
    parser.add_argument("--adx-trend", type=float, default=25.0)
    parser.add_argument("--fee", type=float, default=.001)
    parser.add_argument("--slip", type=float, default=.0005)
    parser.add_argument("--stop", type=float, default=.03)
    parser.add_argument("--target", type=float, default=.08)
    parser.add_argument("--out", type=Path, help="write a new JSON file instead of stdout")
    args = parser.parse_args()
    if args.reserve < 0:
        parser.error("--reserve must be non-negative")
    params = dict(adx_trend=args.adx_trend, trail_atr=args.trail_atr)
    config = {k: v for k, v in vars(args).items() if k not in ("files", "out")}
    results = {}
    span = None
    for path in args.files:
        bars = read_bars(path, args.last_closed, args.reserve)
        dates = (bars[0]["ts"], bars[-1]["ts"])
        if span is not None and dates != span:
            parser.error("Align all symbols to identical 4h timestamps before comparing")
        span = dates
        results[str(path)] = validate(bars, args.warmup, args.window, params,
                                      args.fee, args.slip, args.stop, args.target)
    report = json.dumps(dict(strategy="regime_hybrid_v12_causal", settings=config,
                             results=results), indent=2, allow_nan=False)
    if args.out:
        with args.out.open("x", encoding="utf-8") as dst:
            print(report, file=dst)
    else:
        print(report)


if __name__ == "__main__":
    main()
