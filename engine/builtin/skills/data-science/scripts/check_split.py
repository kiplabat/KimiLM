"""Check exact group separation in a UTF-8 CSV without displaying row values."""
import argparse
import csv
import json
import sys
from collections import Counter

def audit(stream, group, split):
    rows = csv.reader(stream, strict=True)
    header = next(rows, [])
    if (group == split or len(set(header)) != len(header)
            or group not in header or split not in header):
        raise ValueError
    gi, si = header.index(group), header.index(split)
    first, overlap, counts = {}, set(), Counter()
    invalid = total = 0
    for row in rows:
        total += 1
        if len(row) != len(header):
            invalid += 1
            continue
        key, part = row[gi].strip(), row[si].strip()
        if not key or not part:
            invalid += 1
            continue
        counts[part] += 1
        if first.setdefault(key, part) != part:
            overlap.add(key)
    return dict(rows=total, invalid_rows=invalid, groups=len(first),
                partitions=len(counts), overlapping_groups=len(overlap),
                passed=not invalid and not overlap and len(counts) >= 2)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file")
    parser.add_argument("--group", required=True)
    parser.add_argument("--split", required=True)
    args = parser.parse_args()
    try:
        with open(args.file, encoding="utf-8-sig", newline="") as stream:
            result = audit(stream, args.group, args.split)
    except (OSError, ValueError, csv.Error):
        print("Check file access, CSV format and distinct column names.", file=sys.stderr)
        return 2
    print(json.dumps(result))
    return 0 if result["passed"] else 1

if __name__ == "__main__":
    sys.exit(main())
