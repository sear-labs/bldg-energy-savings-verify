# Changelog

Versions follow SemVer; the public API is what `bldg_energy_savings_verify/__init__.py` exports and the command line.

## 0.4.0 - 2026-12-07

Added
- Data quality: readings' measured / estimated / simulated labels are carried to every result
  (`HomeResult.quality`, `estimated_share`, `simulated_share`; `ProgramResult.quality`). A home is labelled
  estimated or simulated when more than `estimated_share_max` (5%) of its use came from such readings;
  unlabelled data says so. Daily frames and billing tables carry optional `estimated` / `simulated` columns.
  `data_quality` is exported.
- Tank heating fuels, off by default (`--fuel other_heating`): `propane_gal` and `heating_oil_gal` fill-to-full
  deliveries, in gal-propane / gal-oil (26.80 / 40.59 kWh-eq per gallon); included in `--fuel total`.

Changed
- The report no longer states that all savings are measured: it prints the program's quality label, a Data
  column per home, and flags homes resting on estimated, simulated or unlabelled readings.
- `synth.simulate_home` labels its output simulated.
- `bldg-energy-upgrade-pilots` is installed from its GitHub tag (`v0.2.0`), so a plain `pip install` works
  without a local clone.

## 0.3.0 - 2026-12-07

Added
- Gas: `--fuel gas` and `home_savings(..., fuel="gas")` / `load_pilot(..., fuel="gas")` /
  `load_pilot_bills(..., fuel="gas")` read `gas_ccf` or `gas_therm` readings (bills or daily reads), one
  unit per site. Daily gas tells OpenEEmeter the meter is gas, so zero-use days are data, not gaps.
- Total energy: `--fuel total` and `total_energy_savings` measure each fuel on its own baseline and add
  them in kWh-equivalent (`kwh_equivalent_factor`; `gas_kwh_per_ccf` default 30.39, therm 29.3071);
  uncertainties in quadrature; fit statistics stay per fuel. `--gas-method` (default `billing`).
- `HomeResult.unit` and `HomeResult.season_totals`; `ProgramResult.unit`. Reports print the unit.

Changed
- Billing tables use a `use` column (`kwh` still accepted as input).
- `program_savings` refuses results in mixed units.

## 0.2.0 - 2026-12-07

Added
- Billing-period method (`--method billing`, `bill_savings`): savings from monthly utility bills, alone or
  joined to smart-meter data (`bills_from_daily`, `combine_bills`), so the baseline can include seasons
  that predate the meter. Day-weighted PRISM/CalTRACK-billing form with a 1 F balance-point search;
  statistics on period totals against Guideline 14's monthly CV(RMSE) threshold (15%).
- Ledger bills: `load_pilot_bills` reads `energy_kwh` rows with `source_type` = `bill` (period ends at the
  read date; starts at the previous read or `period_start=` in notes).
- Billing results flag reporting periods outside the baseline's temperature range.
- Defaults: `billing_cvrmse_max`, `min_baseline_periods`, `billing_balance_point_range_f`.

Changed
- `load_pilot` (daily) now ignores bill rows instead of adding them to the day they were read.

## 0.1.0 - 2026-12-07

First version. Developed under the working name `retrofit-mv`; renamed before the first push.

- Per-home weather-normalized savings on daily data: OpenEEmeter CalTRACK baseline, or a degree-day
  OLS cross-check; winter and summer savings separately.
- ASHRAE Guideline 14 statistics computed from residuals: CV(RMSE), NMBE, fractional savings
  uncertainty with a lag-1 autocorrelation correction.
- Program results: median, range, mean and CI; difference-in-differences against a comparison group;
  a flag when the two disagree (possible non-routine event) or when the saving is indistinguishable
  from zero; exclusions reported.
- Reads roster and RAID-ledger readings via bldg-energy-upgrade-pilots's data spec.
- Markdown M&V report; command line `run`.
- Known-truth simulator and tests.
