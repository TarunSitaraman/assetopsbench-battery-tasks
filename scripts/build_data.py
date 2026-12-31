"""Build the task's data files from the pinned source table, and refuse data that would make the task ambiguous.

  python scripts/build_data.py --csv final_battery_health_dataset.csv

Writes environment/services/data/{asset,iot}.json (served to the agent through the IoT tools) and
tests/capacity_checks.csv (the verifier's own copy). Checks dated on or after the forecast cutoff are dropped,
and the table's ready-made SOH column is never copied. Standard library only.
"""
import argparse
import csv
import hashlib
import io
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TASK = ROOT / "tasks/prognostics/second-life-reuse-screening"
sys.path.insert(0, str(TASK / "tests"))
import verify  # noqa: E402

SOURCE_SHA256 = "99b478f148a1a023f023281b4e318752f654d74a4e11ce6951a0d964a739bf18"
SITE = "SECOND_LIFE_LAB"
DESCRIPTION = "Second-life cylindrical NMC cell (LG INR21700-M50T), first aged with electric-vehicle driving cycles"


def rows_before_cutoff(text):
    rows = [(r["Battery_ID"], int(r["RPT_Number"]), date.fromisoformat(r["Test_Date"][:10]), float(r["Capacity_Ah"]))
            for r in csv.DictReader(io.StringIO(text))]
    rows.sort(key=lambda r: (r[0], r[2]))
    kept = [r for r in rows if r[2] < verify.AS_OF]
    for before, after in zip(kept, kept[1:]):
        if before[0] == after[0] and not (before[2] < after[2] and before[1] < after[1]):
            raise SystemExit(f"{after[0]}: checks are not in one order by date and number")
    if any(not capacity > 0 for *_, capacity in kept):
        raise SystemExit("a capacity is not positive")
    return kept, len(rows) - len(kept)


def margins(table):
    """The smallest distance of any cell from a rule's limit. A close call would make the key arguable."""
    found = {"age_days": 1e9, "recovery_pp": 1e9, "decision_pp": 1e9, "fit_checks": 1e9}
    for rows in table.values():
        found["age_days"] = min(found["age_days"], abs((verify.AS_OF - rows[-1][0]).days - verify.MAX_AGE_DAYS))
        answer = verify.screen(rows)
        if answer["decision"] == verify.STALE:
            continue
        found["decision_pp"] = min(found["decision_pp"], abs(answer["lower_bound_percent"] - verify.LIMIT))
        soh = [100 * capacity / rows[0][1] for _, capacity in rows]
        inside = [i for i, (day, _) in enumerate(rows) if (rows[-1][0] - day).days <= verify.WINDOW_DAYS]
        rises = [soh[i] - soh[i - 1] for i in inside if i]
        found["recovery_pp"] = min([found["recovery_pp"], *(abs(r - verify.RECOVERY_PP) for r in rises)])
        found["fit_checks"] = min(found["fit_checks"], sum(r <= verify.RECOVERY_PP for r in rises))
    return found


REQUIRED = {"age_days": 5, "recovery_pp": 0.02, "decision_pp": 2 * verify.TOLERANCE_PP, "fit_checks": 4}


def write(kept, task=TASK):
    cells = sorted({r[0] for r in kept})
    assets = [{"_id": f"asset:{SITE}:{c}", "assetnum": c, "siteid": SITE, "assettype": "BATTERY_CELL",
               "description": DESCRIPTION, "sensors": ["capacity_ah", "rpt_number"]} for c in cells]
    checks = [{"_id": f"iot:{c}:{day}", "asset_id": c, "timestamp": f"{day}T00:00:00",
               "rpt_number": number, "capacity_ah": capacity} for c, number, day, capacity in kept]
    data = task / "environment/services/data"
    data.mkdir(parents=True, exist_ok=True)
    (data / "asset.json").write_text(json.dumps(assets, indent=1) + "\n")
    (data / "iot.json").write_text(json.dumps(checks, indent=1) + "\n")
    with open(task / "tests/capacity_checks.csv", "w", newline="") as file:
        out = csv.writer(file, lineterminator="\n")
        out.writerow(["cell", "rpt_number", "check_date", "capacity_ah"])
        out.writerows([c, number, day, repr(capacity)] for c, number, day, capacity in kept)


def build(raw, task=TASK, check_hash=True):
    digest = hashlib.sha256(raw).hexdigest()
    if check_hash and digest != SOURCE_SHA256:
        raise SystemExit(f"source SHA-256 differs from the pinned one: {digest}")
    kept, dropped = rows_before_cutoff(raw.decode("utf-8-sig"))
    write(kept, task)
    found = margins(verify.read_table(task / "tests/capacity_checks.csv"))
    close = {k: v for k, v in found.items() if v < REQUIRED[k]}
    if close:
        raise SystemExit(f"too close to a rule's limit for a unique key: {close}")
    return {"cells": len({r[0] for r in kept}), "checks_served": len(kept), "checks_withheld": dropped, "margins": found}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--csv", type=Path, required=True)
    print(json.dumps(build(parser.parse_args().csv.read_bytes()), indent=2))
