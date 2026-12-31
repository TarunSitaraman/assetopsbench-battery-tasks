"""Reference solution. It reads the data the way an agent does, through mcp-tool, and uses NumPy and SciPy.

tests/verify.py computes its reference separately, from its own copy of the table and without these libraries.
"""
import json
import subprocess
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from scipy import stats

SITE = "SECOND_LIFE_LAB"
TODAY, TARGET = date(2024, 12, 1), date(2025, 12, 1)


def call(tool, **arguments):
    done = subprocess.run(["mcp-tool", "call", "iot", tool, json.dumps(arguments)],
                          check=True, capture_output=True, text=True)
    result = json.loads(done.stdout)["structuredContent"]
    result = result.get("result", result)
    if "error" in result:
        raise SystemExit(f"{tool}: {result['error']}")
    return result


def checks(cell):
    rows, cursor = [], None
    while True:
        page = call("history", site_name=SITE, asset_id=cell, **({"cursor": cursor} if cursor else {}))
        rows += page["observations"]
        if not page["has_more"]:
            return rows
        cursor = page["next_cursor"]


def screen(rows):
    days = np.array([date.fromisoformat(r["timestamp"][:10]).toordinal() for r in rows])
    capacity = np.array([r["capacity_ah"] for r in rows], dtype=float)
    soh = 100 * capacity / capacity[0]
    latest = int(days[-1])
    out = {"decision": "insufficient_recent_data", "latest_check": date.fromordinal(latest).isoformat(),
           "latest_soh_percent": float(soh[-1]), "projected_soh_percent": None, "lower_bound_percent": None}
    if TODAY - date.fromordinal(latest) > timedelta(days=90):
        return out
    recovered = np.r_[False, np.diff(soh) > 0.30]
    use = (days >= latest - 365) & ~recovered
    x, y, n = days[use] - latest, soh[use], int(use.sum())
    design = np.c_[np.ones(n), x]
    beta, *_ = np.linalg.lstsq(design, y, rcond=None)
    at = np.array([1.0, TARGET.toordinal() - latest])
    variance = np.sum((y - design @ beta) ** 2) / (n - 2)
    error = np.sqrt(variance * (1 + at @ np.linalg.inv(design.T @ design) @ at))
    projected = float(at @ beta)
    lower = float(projected - stats.t.ppf(0.90, n - 2) * error)
    out.update(decision="reuse" if lower >= 95.0 else "retest", projected_soh_percent=projected,
               lower_bound_percent=lower)
    return out


if __name__ == "__main__":
    cells = call("assets", site_name=SITE)["assets"]
    report = {"as_of": TODAY.isoformat(), "cells": {c["asset_id"]: screen(checks(c["asset_id"])) for c in cells}}
    Path("/app/output/screening.json").write_text(json.dumps(report, indent=2) + "\n")
