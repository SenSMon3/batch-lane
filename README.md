# Batch Lane

A standard-library scheduler for merging compatible inference requests.

```sh
python -m pip install ".[dev]"
python -m pytest
```

To record a CPU run, install the lab dependencies and run

```sh
python -m pip install ".[lab]"
python -m lab.benchmark --json measurements.json
```

Open `docs/index.html` and choose `measurements.json`.
