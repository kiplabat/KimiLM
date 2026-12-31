"""Compare paired, independently scored JSONL observations using Python 3.9+."""
import argparse
import json
import math
import random
import sys
from collections import Counter

def read(path):
    rows = {}
    with open(path, encoding="utf-8") as stream:
        for n, line in enumerate(stream, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError(f"{path}:{n} expected an object")
            key = row.get("id")
            if not isinstance(key, str) or not key.strip() or key in rows:
                raise ValueError(f"{path}:{n} missing or duplicate id")
            for field in ("passed", "critical"):
                if type(row.get(field)) is not bool:
                    raise ValueError(f"{path}:{n} invalid {field}")
            for field in ("ms", "cost"):
                value = row.get(field)
                if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                    raise ValueError(f"{path}:{n} invalid {field}")
            rows[key] = row
    if not rows:
        raise ValueError("empty input")
    return rows

def stats(rows):
    times = sorted(r["ms"] for r in rows.values())
    passed = sum(r["passed"] for r in rows.values())
    total = math.fsum(r["cost"] for r in rows.values())
    return dict(n=len(rows), passed=passed, pass_rate=passed/len(rows),
                p95_ms=times[math.ceil(.95*len(times))-1], total_cost=total,
                cost_per_pass=total/passed if passed else None,
                critical_ids=sorted(k for k,r in rows.items() if r["critical"]))

def interval(a, b, sep, reps, seed):
    """Percentile 95% interval for the pass-rate change, resampling whole cases."""
    cases = {}
    for key in sorted(a):
        name = key.rsplit(sep, 1)[0] if sep else key
        total = cases.setdefault(name, [0, 0])
        total[0] += b[key]["passed"] - a[key]["passed"]
        total[1] += 1
    groups = list(cases.values())
    out = dict(cases=len(groups), pass_rate_change=sum(g[0] for g in groups)/len(a),
               interval95=None, resamples=reps, seed=seed)
    if len(groups) > 1:
        rng = random.Random(seed)
        draws = []
        for _ in range(reps):
            pick = rng.choices(groups, k=len(groups))
            draws.append(sum(g[0] for g in pick)/sum(g[1] for g in pick))
        draws.sort()
        out["interval95"] = [draws[int(.025*(reps-1))], draws[math.ceil(.975*(reps-1))]]
    if len(groups) < 20:
        out["note"] = "Fewer than 20 cases. Inspect individual cases and treat the interval as rough."
    return out

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline")
    parser.add_argument("candidate")
    for field in ("p95-ms", "total-cost"):
        parser.add_argument("--max-"+field, type=float)
    parser.add_argument("--trial-sep", default="",
                        help="separator before the trial number in ids, e.g. / for retry-01/1")
    parser.add_argument("--resamples", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    if args.resamples < 200:
        parser.error("use at least 200 resamples")
    for limit in (args.max_p95_ms, args.max_total_cost):
        if limit is not None and (limit < 0 or not math.isfinite(limit)):
            parser.error("limits must be finite and nonnegative")
    a,b = read(args.baseline),read(args.candidate)
    if a.keys() != b.keys():
        raise ValueError("case IDs differ")
    changes = Counter((a[k]["passed"],b[k]["passed"]) for k in a)
    lost = sorted(k for k in a if a[k]["passed"] and not b[k]["passed"])
    result = stats(b)
    reasons = []
    if lost:
        reasons.append("regression")
    if result["critical_ids"]:
        reasons.append("critical event")
    for name,limit in [("p95_ms",args.max_p95_ms),("total_cost",args.max_total_cost)]:
        if limit is not None and result[name] > limit:
            reasons.append(name)
    print(json.dumps(dict(baseline=stats(a), candidate=result, regressed=lost,
                          improved=changes[False,True], failed_both=changes[False,False],
                          paired=interval(a, b, args.trial_sep, args.resamples, args.seed),
                          flags=reasons),indent=2,allow_nan=False))
    return int(bool(reasons))

if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, OSError, OverflowError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
