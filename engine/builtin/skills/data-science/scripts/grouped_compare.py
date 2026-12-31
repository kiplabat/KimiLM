"""Compare two models' errors on the same rows, resampling whole independent groups.

CSV needs a group column and two numeric error columns (lower is better), such as
absolute errors per spectrum with a specimen ID. Reports the change B - A.
Groups are weighted equally by default, --weight rows weights every row equally.
"""
import argparse
import csv
import json
import math
import random
import sys

def load(stream, group, a, b):
    reader = csv.DictReader(stream, strict=True)
    names = reader.fieldnames or []
    if len({group, a, b}) != 3 or len(set(names)) != len(names) or not {group, a, b} <= set(names):
        raise ValueError("Need three distinct, existing columns and unique column names")
    groups = {}
    for number, row in enumerate(reader, 1):
        key = (row[group] or "").strip()
        try:
            x, y = float(row[a]), float(row[b])
        except (TypeError, ValueError):
            raise ValueError(f"Data row {number} has a non-numeric error") from None
        if not key or not (math.isfinite(x) and math.isfinite(y)):
            raise ValueError(f"Data row {number} has a missing group or non-finite error")
        total = groups.setdefault(key, [0.0, 0.0, 0])
        total[0] += x
        total[1] += y
        total[2] += 1
    if len(groups) < 2:
        raise ValueError("Need at least two independent groups")
    return list(groups.values())

def compare(groups, weight="groups", reps=5000, seed=0):
    rows = sum(g[2] for g in groups)
    if weight == "groups":
        units = [(g[0]/g[2], g[1]/g[2], 1) for g in groups]
    else:
        units = [tuple(g) for g in groups]
    def means(sample):
        n = sum(u[2] for u in sample)
        return math.fsum(u[0] for u in sample)/n, math.fsum(u[1] for u in sample)/n
    mean_a, mean_b = means(units)
    rng = random.Random(seed)
    draws = []
    for _ in range(reps):
        x, y = means(rng.choices(units, k=len(units)))
        draws.append(y-x)
    draws.sort()
    out = dict(rows=rows, groups=len(groups), weight=weight, mean_a=mean_a, mean_b=mean_b,
               change=mean_b-mean_a,
               interval95=[draws[int(.025*(reps-1))], draws[math.ceil(.975*(reps-1))]],
               resamples=reps, seed=seed)
    if len(groups) < 20:
        out["note"] = "Fewer than 20 groups. Percentile intervals tend to be too narrow, so also show group differences."
    return out

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file")
    parser.add_argument("--group", required=True)
    parser.add_argument("--a", required=True, help="baseline error column")
    parser.add_argument("--b", required=True, help="candidate error column")
    parser.add_argument("--weight", choices=["groups", "rows"], default="groups")
    parser.add_argument("--resamples", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    if args.resamples < 200:
        parser.error("use at least 200 resamples")
    try:
        with open(args.file, encoding="utf-8-sig", newline="") as stream:
            groups = load(stream, args.group, args.a, args.b)
    except (OSError, ValueError, csv.Error) as error:
        print(error, file=sys.stderr)
        return 2
    print(json.dumps(compare(groups, args.weight, args.resamples, args.seed), indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())
