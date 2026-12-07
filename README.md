# bldg-energy-savings-verify

**Measured, weather-normalized savings against comparison sites.**

Measure what a home energy retrofit actually saved: weather-normalized savings per home, with a
comparison group when there is one, and an honest statement of the uncertainty.

It works for any building with its own meter (homes, fire stations, clinics, schools); the
examples use homes because the first pilot was residential.

It follows IPMVP Option C (whole-home meter) and reports the fit statistics and fractional savings
uncertainty of ASHRAE Guideline 14. The baseline model is OpenEEmeter's daily CalTRACK model, with a
transparent degree-day regression as the cross-check.

## Why the comparison group matters

A baseline can pass every fit test and still give the wrong answer. If something changes for every
home at once (a rate change, an unusual season, people home more), a baseline fitted to last year
attributes it to the retrofit. Comparison homes, measured over the same months without a retrofit,
see the same change. The difference between the two groups is the saving.

The example plants this case on purpose: 15 simulated homes per arm with a true 10% saving and a 6% rise
in everyone's use partway through. Every baseline passes its fit tests; the baseline-only answer is 5.7%;
the comparison-group answer is 10.9% (95% CI 9.9% to 11.8%), and the report flags the disagreement. The
test suite checks the same case (with a 12% saving).
See `examples/example_report.md`, written by `examples/make_example.py`.

## Install

```bash
pip install -e ".[dev]"
```

Python 3.10–3.13. Depends on `bldg-energy-upgrade-pilots` (the pilot design kit, for the data spec), which pip
installs from its GitHub release tag. To use the engine without a clone:

```bash
pip install "bldg-energy-savings-verify @ git+https://github.com/sear-labs/bldg-energy-savings-verify@v0.4.0"
```

OpenEEmeter 4.1.1 is pinned with three workarounds, each recorded in `pyproject.toml`: it needs
`pandas<3` and `numpy<2.4`, and it imports `pytz` without declaring it.

## Use

```bash
python -m bldg_energy_savings_verify run roster.csv readings.csv --program "Example pilot" --price 0.22 --out report.md
python -m bldg_energy_savings_verify run roster.csv readings.csv --method degree_day      # the transparent cross-check
python -m bldg_energy_savings_verify run roster.csv readings.csv --method billing         # monthly bills, with or without a smart meter
```

- **roster.csv:** one row per home (pseudonymous id, treatment or comparison, install dates, weather
  station, ...). The columns are defined and checked by `bldg-energy-upgrade-pilots`.
- **readings.csv:** meter and weather readings in the SEAR Lab RAID ledger format (one value per row,
  each labelled measured, estimated or simulated).
- **Output:** a Markdown report. Nothing else is written.

From Python:

```python
from bldg_energy_savings_verify import home_savings, program_savings, render_report

r = home_savings(daily_df, "2024-08-01", "2024-08-15", home_id="H01")   # columns: observed (kWh), temperature (F)
r.savings_pct, r.winter_savings_pct, r.summer_savings_pct, r.cvrmse, r.fsu
```

### Monthly bills

A smart meter is not required. Many sites have years of monthly utility bills and only a few months of
interval data, or none. If the meter went in shortly before the work, the winter before the work is
only in the bills, and a daily model cannot see it. `--method billing` fits the baseline on billing
periods instead: each bill's use per day against the period's average heating and cooling
degree-days (the PRISM / CalTRACK billing form, balance points searched every 1 F). Meter data, if
any, is added as complete calendar months where no bill covers them, so bills before the meter and
meter months after the work combine into one record.

In the readings file, a bill is one `energy_kwh` row with `source_type` = `bill`. Its `datetime_utc` is
the meter-read date that ends the period, best written at local noon so the local date is the read
date. The period starts at the previous read; give the first bill `period_start=YYYY-MM-DD` in `notes`.

From Python: `bill_savings(bills, temperature, install_start, install_end)`, where `bills` has columns
`start`, `end` (the next read date, exclusive) and `use` (`kwh` is accepted too). `bills_from_daily` and `combine_bills` build
that table from meter data.

Monthly fits are judged against Guideline 14's monthly bar (CV(RMSE) of 15% or less). The report flags
reporting periods warmer or colder than anything in the baseline, because those savings are extrapolated.

### Gas and total energy

Gas is measured the same way as electricity, in its own unit, on its own baseline.

```bash
python -m bldg_energy_savings_verify run roster.csv readings.csv --method billing --fuel gas
python -m bldg_energy_savings_verify run roster.csv readings.csv --method caltrack --fuel total   # electricity daily, gas from bills
```

- **Gas readings:** `gas_ccf` or `gas_therm` rows, bills (`source_type` = `bill`) or daily reads. One unit
  per site; the loader refuses a site that mixes them.
- **Daily gas:** `home_savings(..., fuel="gas")`. This tells OpenEEmeter the meter is gas, so days of zero
  use (summer, with no gas water heater) count as data, not as gaps that disqualify the baseline.
- **Total energy:** `--fuel total` measures electricity (with `--method`) and gas (with `--gas-method`,
  default `billing`) separately, then adds the predicted and metered use in kWh-equivalent
  (`total_energy_savings`). One ccf is 30.39 kWh-equivalent by default (`gas_kwh_per_ccf`; set it from the
  bill's heat content with `--gas-kwh-per-ccf`); a therm is exactly 29.3071. Uncertainties combine in
  quadrature. Fit statistics stay per fuel, so the total's own CV(RMSE) is blank. A site with no gas is
  counted on electricity alone.
- `--price` is per unit of the fuel measured ($/kWh or $/ccf) and is not applied to total energy.
- **Heating fuel delivered to a tank** (off by default, for users outside Texas): `--fuel other_heating`
  reads `propane_gal` or `heating_oil_gal`, one row per fill-to-full delivery, as bills.

Propane cylinders and vehicle fuel are household energy, not building energy: building upgrades do not
change them, so they belong in household energy and cost tools, not here.

### Estimated and simulated readings

Every reading in the ledger is labelled measured, estimated (a utility's estimated read, a filled gap) or
simulated. The engine accepts all three and carries the labels to the result: each home's savings are
labelled **measured** unless more than 5% of its baseline and reporting use came from estimated readings
(**estimated**) or simulated ones (**simulated**), and the share is always reported (`estimated_share_max`
in `defaults.json`). Data with no labels is **unlabelled**. A program is labelled by its weakest home, and the
report never calls savings measured that rest on estimates. Daily frames and billing tables carry the labels
as optional `estimated` and `simulated` columns (energy from readings labelled so). Simulated homes from
`synth` are labelled simulated.

## What it reports

Per home (from daily data or monthly bills; electricity, gas or total energy): savings in the fuel's unit and percent, winter and summer separately, the data-quality label (savings and comfort rebound move
in opposite directions), CV(RMSE), NMBE, fractional savings uncertainty with an autocorrelation
correction, and flags (short data, a poor fit, an OpenEEmeter disqualification).

Across homes: median, range and mean with a confidence interval; the comparison-group result; total
savings; excluded homes and why; and a flag when the pilot is too small or too noisy to tell the
saving from zero.

Thresholds (CV(RMSE), NMBE, FSU, seasons) live in `src/bldg_energy_savings_verify/data/defaults.json`. They are
program choices; the report prints the ones it used.

## Data

**No household data is in this repository.** Tests and examples use simulated homes
(`bldg_energy_savings_verify.synth`). Real pilot data stays with the program and the evaluator under the study's
data agreement and IRB protocol.

## Tests

```bash
pytest
```

The known-truth tests plant savings in simulated homes and require the engine to recover them, with
both baseline methods, and require the comparison group to catch a non-routine event.

## Licence

MIT (`LICENSE`). OpenEEmeter is Apache 2.0.
