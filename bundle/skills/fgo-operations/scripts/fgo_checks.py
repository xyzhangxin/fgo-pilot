#!/usr/bin/env python3
"""Offline FGO budget and receipt checks. No screen capture, network, or input."""
import argparse, json
from datetime import datetime, timedelta

def nonneg(v):
    x = int(v)
    if x < 0:
        raise argparse.ArgumentTypeError("expected a non-negative integer")
    return x

def pos(v):
    x = nonneg(v)
    if not x:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return x

def ap_target(now, current, cap, target, next_seconds, period):
    if now.utcoffset() is None:
        raise ValueError("timestamp must include timezone")
    if not (current <= cap and target <= cap and next_seconds <= period):
        raise ValueError("AP, target or countdown outside the specified cap/window")
    n = max(0, target - current)
    return now + timedelta(seconds=(next_seconds+(n-1)*period if n else 0))

def safe_draws(free_slots, reserve, max_new_per_batch, balance, cost, max_batches):
    slots = min(free_slots) - reserve
    return min(max(0, slots // max_new_per_batch), balance // cost, max_batches)

def verify_receipt(before, after, count, unit):
    expected = count * unit
    return after <= before and before - after == expected

def lowest_stock(values, qty):
    if not values:
        raise ValueError("at least one actual stock reading is required")
    old = dict(values)
    if len(old) != len(values) or any(n < 0 for n in old.values()):
        raise ValueError("names must be distinct and stocks nonnegative")
    stock = dict(old)
    for _ in range(qty):
        choice = min(stock, key=stock.get)  # ties follow operator-provided order
        stock[choice] += 1
    return {"before": old, "exchange": {k: stock[k] - n for k,n in old.items()}, "after": stock}

def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(dest="action", required=True)
    p = subs.add_parser("ap", help="target time from a fresh AP countdown")
    p.add_argument("--now", type=datetime.fromisoformat, required=True)
    for k in ("current", "cap", "target", "next-seconds"):
        p.add_argument("--"+k, type=nonneg, required=True)
    p.add_argument("--period", type=pos, default=300)
    p = subs.add_parser("draw", help="maximum safe batches given verified capacity")
    p.add_argument("--free-slots", nargs="+", type=nonneg, required=True)
    p.add_argument("--reserve", type=nonneg, default=1)
    p.add_argument("--max-new-per-batch", type=pos, required=True)
    p.add_argument("--balance", type=nonneg, required=True)
    p.add_argument("--cost", type=pos, required=True)
    p.add_argument("--max-batches", type=nonneg, required=True)
    p = subs.add_parser("receipt", help="verify the actual currency delta only")
    p.add_argument("--before", type=nonneg, required=True)
    p.add_argument("--after", type=nonneg, required=True)
    p.add_argument("--count", type=nonneg, required=True)
    p.add_argument("--unit", type=nonneg, required=True)
    p = subs.add_parser("vouchers", help="allocate tickets to the lowest actual stock")
    p.add_argument("--stock", nargs="+", required=True, metavar="NAME=COUNT")
    p.add_argument("--quantity", type=nonneg, required=True)
    a = cli.parse_args(argv)
    try:
        if a.action == "ap":
            out = {"at": ap_target(a.now,a.current,a.cap,a.target,a.next_seconds,a.period).isoformat()}
        elif a.action == "draw":
            out = {"batches": safe_draws(a.free_slots,a.reserve,a.max_new_per_batch,a.balance,a.cost,a.max_batches)}
        elif a.action == "receipt":
            out = {"matches": verify_receipt(a.before,a.after,a.count,a.unit)}
        else:
            out = lowest_stock([(name, nonneg(n)) for name,n in (x.rsplit("=",1) for x in a.stock)],a.quantity)
    except (ValueError, argparse.ArgumentTypeError) as e:
        cli.error(str(e))
    print(json.dumps(out, ensure_ascii=False))
    return 1 if a.action == "receipt" and not out["matches"] else 0

if __name__=="__main__":
    raise SystemExit(main())
