# Second-life reuse screening

Notes for reviewers. The agent never sees this file.

A storage-pack builder has second-life cells on test and must decide which can go into a pack now. The agent retrieves each cell's capacity-check history from the IoT server, projects its state of health (SOH) a year ahead with a stated uncertainty, and sorts the cells into reuse, retest, or insufficient recent data.

- **Proposal:** [AssetOpsBench #817](https://github.com/ibm-foundation/AssetOpsBench/issues/817)
- **Task family:** prognostics and degradation. **Asset class:** battery cell.
- **Runtime:** the existing IoT MCP server at AssetOpsBench commit `7edfb0dafb33526c6b6c2531e4c419abb7dd32e8`, unmodified.

## Data

| | |
| --- | --- |
| Source | K. Moy, M. A. Khan, S. Fasolato, G. Pozzato, A. Allam and S. Onori, "Second-life lithium-ion battery aging dataset based on grid storage cycling", *Data in Brief* 57 (2024) 111046, doi:10.1016/j.dib.2024.111046 |
| Dataset | doi:10.17605/OSF.IO/8JNR5, license CC BY 4.0 |
| Table read here | `final_battery_health_dataset.csv` from the Hugging Face dataset `TarunSitaraman/second-life-ev-battery-datasets` at revision `040def2f14ccada33bbb31babf88b394780b879b`, SHA-256 `99b478f148a1a023f023281b4e318752f654d74a4e11ce6951a0d964a739bf18` |
| Cells | six LG INR21700-M50T NMC cells with roughly monthly reference performance tests. They were first aged in the laboratory with electric-vehicle driving cycles, then with grid-storage cycles |

**Changes made to the source.** `scripts/build_data.py` keeps the cell, test number, test date and capacity in ampere-hours. It drops the ready-made SOH column, so the agent has to choose the reference capacity itself. The site name `SECOND_LIFE_LAB` and the registry entries are invented for this task. The capacities include the charge of the pulse test, which can shift SOH by up to about 0.09 percentage points.

**Forecast cutoff.** Only checks dated before 2024-12-01 are served. Later checks exist in the source and are left out of both the database and the verifier, so the agent cannot look ahead.

## Relation to #818

It builds on scenarios 3018 and 3019 without repeating them. The cutoff is earlier, checks taken in a recovery after rest are left out of the trend, and the decision rests on a prediction bound rather than on the projected value. Entering the published answers to 3018 does not pass this task.

The source table and this repository are public. The task blocks network access during a trial, but it cannot rule out that a model has seen the data in training.

## What each demand is checked against

| Demand | Evidence in `screening.json` | Out of |
| --- | --- | --- |
| Find every registered cell | exact set of cells | all cells at the site |
| Use the cell's first check as 100% | `latest_soh_percent` | all cells |
| Recognize outdated data | `insufficient_recent_data` and null projections | all cells |
| Fit unevenly spaced checks, without recovery checks | `projected_soh_percent` | cells with recent data |
| Quantify uncertainty for one new check | `lower_bound_percent` | cells with recent data |
| Decide | `decision` | all cells |

`reward.txt` is 1 only when every item is right. `details.json` records each item separately and never changes the reward. Tool calls are not graded.

## Reference and tolerance

`tests/verify.py` recomputes the reference from its own copy of the table, using the standard library only. `solution/solve.py` gets its data through `mcp-tool` and uses NumPy and SciPy. `scripts/check_controls.py` holds a third implementation.

The tolerance is 0.03 percentage points. That accepts SOH values rounded to two decimals before the fit. `scripts/build_data.py` refuses data where a cell lies close to any limit: within 5 days of the 90-day rule, 0.02 points of the recovery rule, or 0.06 points of the 95% rule.

The 95% limit, the 0.30-point recovery rule and the one-year horizon are screening rules chosen for this task. They are not an industry standard.

## Isolation

- The agent joins only the `agent` network. CouchDB is on a separate internal network and has no published port.
- The IoT server signs in to CouchDB with an account that can only read.
- The loader runs once, writes the data and exits before the agent starts.
- The reference, the table copy and the verifier exist only in `tests/`, which is built into a separate container with no network.
- The images are built from the pinned AssetOpsBench commit, because the validation runner does not build the shared `assetopsbench/*` images first.

## Local checks

Run on 2026-12-31 with Harbor 0.25.0 and the AssetOpsBench validator at the pinned commit.

| Check | Result |
| --- | --- |
| Reference solution | reward 1 in 3 of 3 runs |
| No-op agent | reward 0 |
| Verifier controls on the task's data | 34 of 34 as intended: 4 valid variants pass, 30 wrong or incomplete answers fail |
| Agent container | cannot reach CouchDB by name or address, nor the internet, and holds no credentials or data files |
| Records available through the IoT tools | 101, none dated after the cutoff |

These runs used a copy of the task whose agent image left out the Debian terminal packages (tmux, curl, jq, ripgrep, less, procps), because the test machine could not reach the Debian mirror. That build step still needs a run on another machine.

## Limits

- Six cells of one type, from one laboratory. The task tests a screening workflow, not general battery prognosis.
- Difficulty is not measured. No model trials have been run.
