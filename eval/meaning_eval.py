"""Run python -m eval.meaning_eval from the repository root."""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

from server.meaning import lookup


def evaluate(row):
    target = lookup(row["ref"])
    result = {"id": row["id"], "ref": row["ref"], "covered": bool(target)}
    for method in ("main", "fork"):
        hits = [(text, value) for text in row[method] if (value := lookup(text))]
        result[method + "_canonical"] = bool(target and target["headword"] in row[method])
        found = any(value == target for _, value in hits)
        extra = any(value != target for _, value in hits)
        result[method] = ("mixed" if extra else "hit") if found else ("other" if hits else "none")
        result[method + "_vi"] = " / ".join(f"{text} → {value['vi']}" for text, value in hits)
        result[method + "_kind"] = target["kind"] if found else ""
    return result


def main():
    path = Path(__file__).with_name("meaning-input.json")
    rows = [evaluate(x) for x in json.loads(path.read_text(encoding="utf-8"))]
    print("covered", sum(r["covered"] for r in rows), "/", len(rows))
    for method in ("main", "fork"):
        print(method, "headword only", sum(r[method + "_canonical"] for r in rows))
        print(method, Counter(r[method] for r in rows), Counter(r[method + "_kind"] for r in rows))
    if len(sys.argv) == 2:
        with open(sys.argv[1], "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    main()
