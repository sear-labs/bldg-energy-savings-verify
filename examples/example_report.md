# Measurement and verification: Simulated pilot (known truth: 10% saving, 6% fleet-wide rise)

**Method:** daily baseline regressed on outdoor temperature (degree-day OLS), 365 days before installation, projected onto 365 days after it (IPMVP Option C, whole-building meter). Fit statistics and fractional savings uncertainty follow ASHRAE Guideline 14. Thresholds used: CV(RMSE) ≤ 25%, |NMBE| ≤ 0.5%, FSU ≤ 50% at 68% confidence.

## Result

- **Treated homes:** 15; **comparison homes:** 15
- **Median saving per home:** 5.5% (range 4.5% to 7.4%)
- **Mean saving:** 5.7% (95% CI 5.2% to 6.3%, p = 0.000)
- **Against the comparison group:** 10.9% (95% CI 9.9% to 11.8%)
- **By season (treated, mean):** winter 5.6%, summer 5.6%
- **Total metered savings:** 6,357 kWh over the reporting period (about $1,399 at $0.220/kWh)

## Flags

- comparison homes changed by -5.1% without a retrofit: the baseline-only result (5.7%) and the comparison-group result (10.9%) disagree; suspect a non-routine event and report the comparison-group result
- 30 of 30 homes rest partly on estimated or simulated readings (up to 100% of a home's use); their savings are labelled estimated or simulated, not measured

## Per home

| Home | Arm | Saving | Winter | Summer | CV(RMSE) | NMBE | FSU | Fit | Data | Notes |
|---|---|---:|---:|---:|---:|---:|---:|---|---|---|
| T000 | treatment | 4.6% | 7.2% | 4.9% | 9.0% | -0.00% | 23% | pass | simulated (100% not measured) |  |
| T001 | treatment | 5.0% | 5.3% | 2.8% | 9.4% | -0.00% | 20% | pass | simulated (100% not measured) |  |
| T002 | treatment | 5.1% | 5.6% | 3.8% | 9.6% | -0.00% | 21% | pass | simulated (100% not measured) |  |
| T003 | treatment | 4.9% | 3.8% | 5.8% | 9.0% | 0.00% | 20% | pass | simulated (100% not measured) |  |
| T004 | treatment | 5.9% | 5.2% | 6.6% | 8.8% | 0.00% | 17% | pass | simulated (100% not measured) |  |
| T005 | treatment | 6.9% | 6.2% | 8.4% | 9.7% | -0.00% | 16% | pass | simulated (100% not measured) |  |
| T006 | treatment | 6.6% | 4.5% | 6.5% | 9.1% | -0.00% | 14% | pass | simulated (100% not measured) |  |
| T007 | treatment | 6.0% | 3.5% | 6.8% | 8.9% | -0.00% | 16% | pass | simulated (100% not measured) |  |
| T008 | treatment | 5.5% | 4.0% | 2.5% | 9.9% | -0.00% | 19% | pass | simulated (100% not measured) |  |
| T009 | treatment | 4.5% | 3.5% | 5.5% | 10.0% | -0.00% | 26% | pass | simulated (100% not measured) |  |
| T010 | treatment | 6.9% | 5.8% | 7.9% | 10.1% | -0.00% | 17% | pass | simulated (100% not measured) |  |
| T011 | treatment | 4.8% | 2.4% | 6.5% | 10.3% | -0.00% | 26% | pass | simulated (100% not measured) |  |
| T012 | treatment | 6.9% | 8.3% | 6.7% | 9.8% | -0.00% | 15% | pass | simulated (100% not measured) |  |
| T013 | treatment | 5.0% | 7.9% | 4.6% | 9.7% | -0.00% | 22% | pass | simulated (100% not measured) |  |
| T014 | treatment | 7.4% | 10.5% | 4.5% | 8.9% | -0.00% | 13% | pass | simulated (100% not measured) |  |
| C015 | comparison | -7.5% | -6.7% | -7.1% | 9.1% | -0.00% | 14% | pass | simulated (100% not measured) |  |
| C016 | comparison | -5.3% | -4.9% | -7.7% | 8.8% | -0.00% | 18% | pass | simulated (100% not measured) |  |
| C017 | comparison | -5.0% | -4.9% | -6.3% | 10.0% | -0.00% | 22% | pass | simulated (100% not measured) |  |
| C018 | comparison | -2.5% | 1.2% | -7.4% | 9.4% | -0.00% | 44% | pass | simulated (100% not measured) |  |
| C019 | comparison | -4.3% | -3.3% | -5.9% | 9.6% | -0.00% | 24% | pass | simulated (100% not measured) |  |
| C020 | comparison | -6.8% | -7.5% | -5.6% | 9.5% | -0.00% | 16% | pass | simulated (100% not measured) |  |
| C021 | comparison | -4.7% | -2.0% | -5.5% | 9.2% | -0.00% | 22% | pass | simulated (100% not measured) |  |
| C022 | comparison | -6.8% | -4.4% | -8.0% | 9.5% | 0.00% | 15% | pass | simulated (100% not measured) |  |
| C023 | comparison | -4.2% | -2.0% | -8.8% | 9.5% | -0.00% | 27% | pass | simulated (100% not measured) |  |
| C024 | comparison | -7.3% | -7.6% | -8.5% | 10.0% | -0.00% | 14% | pass | simulated (100% not measured) |  |
| C025 | comparison | -5.3% | -3.7% | -8.6% | 9.2% | -0.00% | 19% | pass | simulated (100% not measured) |  |
| C026 | comparison | -2.5% | -0.1% | -7.6% | 9.5% | -0.00% | 45% | pass | simulated (100% not measured) |  |
| C027 | comparison | -5.2% | -3.8% | -6.0% | 9.3% | -0.00% | 20% | pass | simulated (100% not measured) |  |
| C028 | comparison | -4.4% | -0.4% | -6.1% | 9.3% | -0.00% | 23% | pass | simulated (100% not measured) |  |
| C029 | comparison | -5.4% | -4.5% | -7.1% | 9.3% | -0.00% | 18% | pass | simulated (100% not measured) |  |

*Data quality: simulated (the weakest home's label; see the Data column). Savings resting on estimated, simulated or unlabelled readings are not measured savings. Household data is not published.*
