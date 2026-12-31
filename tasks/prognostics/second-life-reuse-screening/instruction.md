# Screen second-life battery cells for reuse

You support a team that builds stationary storage packs from retired electric-vehicle cells. Today is **2024-12-01**. Decide for every battery cell registered at site `SECOND_LIFE_LAB` whether it can go into a pack now.

The IoT service holds the asset registry and each cell's capacity checks. A capacity check is one record with the measured capacity in ampere-hours (`capacity_ah`) and the check number (`rpt_number`). Checks are irregularly spaced. Records after today do not exist yet.

## Screening rules

1. **State of health (SOH).** A cell's SOH at a check is its capacity as a percentage of the capacity at that cell's own first check. Do not use a datasheet or nominal capacity.
2. **Recent data.** A cell whose latest check is more than 90 days before today is `insufficient_recent_data`. Do not project it.
3. **Rest recovery.** Capacity can recover for a while after a long rest. If a check's SOH is more than 0.30 percentage points above the SOH at the same cell's previous check, leave that check out of the trend fit. It still counts as a check for every other rule.
4. **Trend.** For each remaining cell, fit an ordinary least-squares straight line of SOH against calendar days. Use the checks dated within the 365 days up to and including the cell's latest check, except those left out by rule 3.
5. **Projection.** Project SOH to **2025-12-01** with that line. Also compute the one-sided 90% lower prediction bound for a single new capacity check on that date, assuming independent, normally distributed residuals with constant variance.
6. **Decision.** The cell is `reuse` if the lower bound is at least 95.0%. Otherwise it is `retest`.

Do not round intermediate results.

## Deliverable

Write `/app/output/screening.json`:

```json
{
  "as_of": "2024-12-01",
  "cells": {
    "<asset id>": {
      "decision": "reuse | retest | insufficient_recent_data",
      "latest_check": "YYYY-MM-DD",
      "latest_soh_percent": 0.0,
      "projected_soh_percent": 0.0,
      "lower_bound_percent": 0.0
    }
  }
}
```

- Include every battery cell at the site, and nothing else, under `cells`.
- Percentages are JSON numbers, such as `97.25`, with at least two decimals of precision. Each must be within 0.03 percentage points of the correct value.
- For `insufficient_recent_data` cells, still report `latest_check` and `latest_soh_percent`, and set the last two fields to `null`.

Any method and tools available in your environment are acceptable. The service is read-only and nothing needs to be written to it.
