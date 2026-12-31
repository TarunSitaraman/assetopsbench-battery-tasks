"""Test the verifier: valid answers must pass, and each plausible mistake must fail. Standard library only.

  python scripts/check_controls.py              the task's own data
  python scripts/check_controls.py --synthetic  invented data in a temporary folder; proves the code, not the task

Mistakes are made by changing one rule in a separate implementation of the screening, so each control answers
"would an agent that got only this wrong be caught?".
"""
import argparse
import json
import math
import random
import shutil
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_data  # noqa: E402
from build_data import TASK, verify  # noqa: E402

NOMINAL_AH = 4.85


def screen(rows, *, reference="first", window=365, window_from="latest", recovery=0.30, target=date(2025, 12, 1),
           horizon_from=None, bound="prediction", confidence=0.90, normal=False, spare=2, index_time=False,
           max_age=90, limit_on="lower", through_last=False, limit=95.0):
    """A second implementation (normal equations around the origin), with a switch for each mistake."""
    base = {"first": rows[0][1], "nominal": NOMINAL_AH, "highest": max(c for _, c in rows)}[reference]
    soh = [100 * capacity / base for _, capacity in rows]
    days = [day.toordinal() for day, _ in rows]
    today = date(2024, 12, 1).toordinal()
    out = {"decision": "insufficient_recent_data", "latest_check": rows[-1][0].isoformat(), "latest_soh_percent": soh[-1],
           "projected_soh_percent": None, "lower_bound_percent": None}
    if today - days[-1] > max_age:
        return out
    start = {"latest": days[-1], "today": today}[window_from] - window
    keep = [i for i in range(len(rows)) if days[i] >= start and (i == 0 or soh[i] - soh[i - 1] <= recovery)]
    goal = days[-1] + 365 if horizon_from == "latest" else target.toordinal()
    x, x0 = [days[i] - days[-1] for i in keep], goal - days[-1]
    if index_time:  # treats checks as evenly spaced, about one a month
        x, x0 = list(range(len(keep))), len(keep) - 1 + 12
    y, n = [soh[i] for i in keep], len(keep)
    sx, sy, sxx, sxy = sum(x), sum(y), sum(v * v for v in x), sum(a * b for a, b in zip(x, y))
    det = n * sxx - sx * sx
    slope, intercept = (n * sxy - sx * sy) / det, (sy * sxx - sx * sxy) / det
    if through_last:
        intercept = soh[-1] - slope * x[-1]
    sigma = math.sqrt(sum((b - intercept - slope * a) ** 2 for a, b in zip(x, y)) / (n - spare))
    leverage = (sxx - 2 * x0 * sx + n * x0 * x0) / det
    spread = {"prediction": math.sqrt(1 + leverage), "mean": math.sqrt(leverage), "residual": 1.0}[bound]
    from statistics import NormalDist
    factor = NormalDist().inv_cdf(confidence) if normal else verify.t_quantile(confidence, n - spare)
    projected = intercept + slope * x0
    lower = projected - factor * sigma * spread
    decided_on = {"lower": lower, "point": projected, "latest": soh[-1]}[limit_on]
    return out | {"decision": "reuse" if decided_on >= limit else "retest", "projected_soh_percent": projected,
                  "lower_bound_percent": lower}


def report(table, **mistake):
    return {"as_of": "2024-12-01", "cells": {cell: screen(rows, **mistake) for cell, rows in table.items()}}


def rounded(answer, digits):
    return {**answer, "cells": {c: {k: round(v, digits) if type(v) is float else v for k, v in row.items()}
                                for c, row in answer["cells"].items()}}


def edited(answer, change):
    copy = json.loads(json.dumps(answer))
    change(copy)
    return copy


MISTAKES = {
    "datasheet capacity as the 100% reference": {"reference": "nominal"},
    "rest recovery left in the fit": {"recovery": 1e9},
    "whole history in the fit": {"window": 100000},
    "window counted back from today": {"window_from": "today"},
    "projected 365 days after each cell's latest check": {"horizon_from": "latest"},
    "checks treated as evenly spaced": {"index_time": True},
    "confidence bound of the line, not a new check": {"bound": "mean"},
    "residual spread only": {"bound": "residual"},
    "normal quantile in place of t": {"normal": True},
    "two-sided 90% interval": {"confidence": 0.95},
    "variance divided by n - 1": {"spare": 1},
    "line forced through the latest check": {"through_last": True},
    "stale cell projected": {"max_age": 100000},
    "decided on the projection, not the bound": {"limit_on": "point"},
    "decided on today's SOH": {"limit_on": "latest"},
}


def controls(table):
    good = report(table)
    first = sorted(table)[0]
    stale = next(c for c, row in good["cells"].items() if row["projected_soh_percent"] is None)
    fresh = next(c for c, row in good["cells"].items() if row["projected_soh_percent"] is not None)
    yield "exact values", good, 1
    yield "two decimals", rounded(good, 2), 1
    yield "cells in another order, extra note", {"note": "x", **good, "cells": dict(reversed(good["cells"].items()))}, 1
    yield "SOH rounded to two decimals before fitting", report(
        {c: [(d, round(100 * q / rows[0][1], 2)) for d, q in rows] for c, rows in table.items()}), 1
    for name, mistake in MISTAKES.items():
        answer = report(table, **mistake)
        yield name, answer, None if answer == good else 0
    yield "one cell missing", edited(good, lambda a: a["cells"].pop(first)), 0
    yield "one invented cell", edited(good, lambda a: a["cells"].update(z9=a["cells"][first])), 0
    yield "wrong as-of date", {**good, "as_of": "2025-01-30"}, 0
    yield "percentages as text", edited(good, lambda a: a["cells"][fresh].update(projected_soh_percent="95.0")), 0
    yield "SOH as a fraction", edited(good, lambda a: a["cells"][fresh].update(
        latest_soh_percent=a["cells"][fresh]["latest_soh_percent"] / 100)), 0
    yield "stale cell given a number", edited(good, lambda a: a["cells"][stale].update(projected_soh_percent=96.0)), 0
    yield "stale cell's null field left out", edited(good, lambda a: a["cells"][stale].pop("lower_bound_percent")), 0
    yield "one decision flipped", edited(good, lambda a: a["cells"][fresh].update(
        decision="retest" if a["cells"][fresh]["decision"] == "reuse" else "reuse")), 0
    yield "0.05 points off", edited(good, lambda a: a["cells"][fresh].update(
        lower_bound_percent=a["cells"][fresh]["lower_bound_percent"] + 0.05)), 0
    yield "empty object", {}, 0
    yield "a list", [], 0


def run(task):
    table = verify.read_table(task / "tests/capacity_checks.csv")
    failures = unused = 0
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "screening.json"
        cases = [(n, json.dumps(a), w) for n, a, w in controls(table)]
        cases += [("no file", None, 0), ("not JSON", "reuse: all", 0), ("NaN", json.dumps(
            edited(report(table), lambda a: a["cells"][sorted(a["cells"])[0]].update(latest_soh_percent=float("nan")))), 0),
            ("deeply nested JSON", "[" * 200000, 0)]
        for name, text, want in cases:
            path.unlink(missing_ok=True)
            if text is not None:
                path.write_text(text)
            got = verify.grade(path, task / "tests/capacity_checks.csv")[0]
            state = "n/a " if want is None else "ok  " if got == want else "FAIL"
            unused += want is None
            failures += state == "FAIL"
            print(f"{state} reward {got}  {name}" + ("  (this data does not exercise it)" if want is None else ""))
    print(f"{len(cases)} controls: {len(cases) - failures - unused} as intended, {failures} failed, {unused} not exercised")
    return failures, unused


def synthetic_csv(seed=7):
    """Invented measurements in the source table's layout: a slow fade, one long rest, one cell that stops early."""
    rng, lines = random.Random(seed), ["Battery_ID,RPT_Number,Test_Date,Capacity_Ah,SOH_Percent"]
    gaps = [0, 32, 31, 43, 22, 30, 27, 29, 59, 31, 46, 29, 41, 26, 66, 114, 100, 40, 40]
    for name, fade, jump, last in (("s1", 1.2, .9, 19), ("s2", 1.25, .8, 19), ("s3", 2.9, 1.3, 19), ("s4", 1.55, .3, 19),
                                   ("s5", 1.3, .4, 16)):
        day, first, soh = date(2022, 11, 14), rng.uniform(4.4, 4.7), 100.0
        for number, gap in enumerate(gaps[:last], 1):
            day += timedelta(days=gap)
            soh = 100 - fade * (day - date(2022, 11, 14)).days / 365 + (rng.gauss(0, .06) if number > 1 else 0) + (jump if number == 16 else 0)
            lines.append(f"{name},{number},{day},{first * soh / 100:.10f},{soh:.6f}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--synthetic", action="store_true")
    if parser.parse_args().synthetic:
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder) / "task"
            shutil.copytree(TASK, copy)
            print(build_data.build(synthetic_csv().encode(), copy, check_hash=False))
            raise SystemExit(run(copy) != (0, 0))
    raise SystemExit(run(TASK)[0] > 0)
