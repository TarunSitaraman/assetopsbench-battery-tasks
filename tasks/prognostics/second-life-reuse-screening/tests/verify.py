"""Grade screening.json against a reference recomputed from the pinned table. Standard library only.

Reward 1 only if every cell has the right decision, latest check, SOH, projection and lower bound.
details.json records each check on its own, for diagnosis; it never changes the reward.
"""
import csv
import json
import math
from datetime import date
from pathlib import Path

AS_OF, TARGET = date(2024, 12, 1), date(2025, 12, 1)
MAX_AGE_DAYS, WINDOW_DAYS = 90, 365
RECOVERY_PP, LIMIT, CONFIDENCE = 0.30, 95.0, 0.90
TOLERANCE_PP = 0.03
STALE = "insufficient_recent_data"
FIELDS = ("decision", "latest_check", "latest_soh_percent", "projected_soh_percent", "lower_bound_percent")


def t_quantile(p, df):
    """Student's t quantile for p > 0.5: bisection on a Simpson integral of the density."""
    scale = math.exp(math.lgamma((df + 1) / 2) - math.lgamma(df / 2)) / math.sqrt(df * math.pi)

    def cdf(x, steps=2000):
        h = x / steps
        total = sum((1 if i in (0, steps) else 4 if i % 2 else 2) * (1 + (i * h) ** 2 / df) ** (-(df + 1) / 2)
                    for i in range(steps + 1))
        return 0.5 + scale * total * h / 3

    low, high = 0.0, 50.0
    for _ in range(60):
        middle = (low + high) / 2
        low, high = (middle, high) if cdf(middle) < p else (low, middle)
    return (low + high) / 2


def read_table(path):
    cells = {}
    with open(path, newline="") as file:
        for row in csv.DictReader(file):
            cells.setdefault(row["cell"], []).append((date.fromisoformat(row["check_date"]), float(row["capacity_ah"])))
    return {cell: sorted(rows) for cell, rows in cells.items()}


def screen(rows):
    first = rows[0][1]
    soh = [(day, 100 * capacity / first) for day, capacity in rows]
    latest, latest_soh = soh[-1]
    out = dict.fromkeys(FIELDS) | {"decision": STALE, "latest_check": latest.isoformat(), "latest_soh_percent": latest_soh}
    if (AS_OF - latest).days > MAX_AGE_DAYS:
        return out
    points = [((day - latest).days, value) for i, (day, value) in enumerate(soh)
              if (latest - day).days <= WINDOW_DAYS and not (i and value - soh[i - 1][1] > RECOVERY_PP)]
    n = len(points)
    mean_x, mean_y = sum(x for x, _ in points) / n, sum(y for _, y in points) / n
    sxx = sum((x - mean_x) ** 2 for x, _ in points)
    slope = sum((x - mean_x) * (y - mean_y) for x, y in points) / sxx
    residual = math.sqrt(sum((y - mean_y - slope * (x - mean_x)) ** 2 for x, y in points) / (n - 2))
    ahead = (TARGET - latest).days - mean_x
    projected = mean_y + slope * ahead
    lower = projected - t_quantile(CONFIDENCE, n - 2) * residual * math.sqrt(1 + 1 / n + ahead ** 2 / sxx)
    return out | {"decision": "reuse" if lower >= LIMIT else "retest", "projected_soh_percent": projected,
                  "lower_bound_percent": lower}


def matches(field, got, want):
    if want is None or field in ("decision", "latest_check"):
        return got == want
    return type(got) in (int, float) and math.isfinite(got) and abs(got - want) <= TOLERANCE_PP


def unique_keys(pairs):
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError("duplicate key")
    return dict(pairs)


def grade(answer_path, table_path):
    """Return (reward, details)."""
    reference = {cell: screen(rows) for cell, rows in read_table(table_path).items()}
    details = {"readable": False, "as_of": False, "cells_exact": False, "checks": {}}
    try:
        answer = json.loads(Path(answer_path).read_text(), object_pairs_hook=unique_keys)
        cells = answer["cells"]
        details["as_of"] = answer["as_of"] == AS_OF.isoformat()
        details["cells_exact"] = set(cells) == set(reference)
        for cell, want in reference.items():
            got = cells.get(cell)
            details["checks"][cell] = {
                field: isinstance(got, dict) and field in got and matches(field, got[field], want[field])
                for field in FIELDS}
        details["readable"] = True
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError) as error:
        details["problem"] = type(error).__name__
    passed = (details["readable"] and details["as_of"] and details["cells_exact"]
              and all(all(row.values()) for row in details["checks"].values()))
    return int(passed), details


if __name__ == "__main__":
    reward, details = grade("/app/output/screening.json", Path(__file__).with_name("capacity_checks.csv"))
    logs = Path("/logs/verifier")
    logs.mkdir(parents=True, exist_ok=True)
    (logs / "details.json").write_text(json.dumps(details, indent=2) + "\n")
    (logs / "reward.txt").write_text(str(reward))
