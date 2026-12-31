# AssetOpsBench battery tasks

[Harbor](https://docs.harborframework.com/tasks/overview) tasks on battery health, written for [AssetOpsBench](https://github.com/ibm-foundation/AssetOpsBench). The scope is discussed in [issue #817](https://github.com/ibm-foundation/AssetOpsBench/issues/817).

| Task | What the agent does |
| --- | --- |
| [`prognostics/second-life-reuse-screening`](tasks/prognostics/second-life-reuse-screening/README.md) | Projects the health of second-life cells and decides which to reuse, which to retest and which lack recent data |

## Check the task

With Python 3.12 or later, no other packages needed:

```sh
python scripts/check_controls.py              # valid answers pass, plausible mistakes fail
python scripts/check_controls.py --synthetic  # the same on invented data
```

With Docker and an AssetOpsBench checkout set up as its [validation guide](https://github.com/ibm-foundation/AssetOpsBench/blob/main/docs/scenario-contributions/validation.md#local-use) describes:

```sh
python scripts/scenario_review/validate.py /path/to/tasks/prognostics/second-life-reuse-screening \
  --proposal 817 --execute --jobs-dir /tmp/battery-jobs
```

## Rebuild the data

Download `final_battery_health_dataset.csv` at the revision named in the task's README, then:

```sh
python scripts/build_data.py --csv final_battery_health_dataset.csv
```

The script checks the file's SHA-256 before it writes anything.

## License

The code and task files are under the [Apache License 2.0](LICENSE).

The battery measurements are derived from Moy et al. 2024, doi:10.17605/OSF.IO/8JNR5, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The task's README gives the full citation and lists the changes.
