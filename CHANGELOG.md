# Changelog

Versions follow SemVer; the public API is what `bldg_energy_savings_verify/__init__.py` exports and the command line.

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
