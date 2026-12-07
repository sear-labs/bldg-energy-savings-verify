# bldg-energy-savings-verify conventions

The portable standard governs this repo. Read it before working here:
  https://github.com/sear-labs/code-standard    canonical - same from any machine
  a local clone, if you have one                faster; e.g. C:\Users\<you>\dev\repo\ops\code-standard

# Part 11 - This project specifically

**What it is.** Tool #1 of the North Texas center's Green Warriors tools: weather-normalized savings
measurement with comparison groups (IPMVP Option C, ASHRAE Guideline 14 statistics), built on
OpenEEmeter; electricity, gas or total energy, from daily reads or monthly bills. It is the basis for SEAR Lab acting as a program's third-party evaluator. Started
2026-12-07 by the Green Warriors chat after Jones approved the plan.

**Archetype C (library)**, imported by the calculator in tool #3. SemVer, `CHANGELOG.md`.

**The four axes (2026-12-07):**
- Sensitivity: code publishable. Pilot household data is IRB-covered and NEVER enters this repo;
  tests use `bldg_energy_savings_verify.synth` only. Running the engine on real pilot data happens outside the repo,
  and only with Jones's go-ahead for that dataset.
- Activity: actively developed, so git.
- Syncing folder: no; `dev\repo\projects\`, outside OneDrive.
- Writers: one machine (IE-132612).

**Remote: `sear-labs/bldg-energy-savings-verify`, public** (Jones, 2026-12-07: "are these ready to be public? ... if so lets do it"). Name approved by Jones 2026-12-07 (relayed by the TES chat; was `retrofit-mv`).
The name is now frozen. GitHub description "Measured, weather-normalized savings against comparison sites"; topics building, energy-efficiency, measurement-and-verification, evaluation, pilot-design, weather-normalization, openeemeter, ashrae-guideline-14.

**Depends on bldg-energy-upgrade-pilots** (data spec). Until that has a remote, CI cannot install it; the
workflow is in place but will fail until both repos exist on sear-labs.

**eemeter 4.1.1 workarounds** (all in pyproject.toml): pandas<3, numpy<2.4, pytz undeclared. The daily
model is exported at `eemeter.eemeter`, not the top-level `eemeter`. Its daily CV(RMSE) disqualification
threshold defaults to 1.0; this package applies its own thresholds from `data/defaults.json`.

**Known limits (v0.4):** the 5% estimated-share threshold is a program choice, not a standard; total energy adds fuels measured separately (no joint model) and
treats their baseline errors as independent; the billing method needs at least 6 baseline billing periods and judges them
against Guideline 14's monthly bar; the daily methods do not yet flag extrapolation beyond the baseline's
temperature range (the billing method does); the FSU coefficient 1.26 is Guideline 14's monthly
approximation, applied to daily data as well; the CalTRACK parameter count used for
CV(RMSE) degrees of freedom is a best-effort read of eemeter internals; comparison-group inference is a
Welch t on per-home percent savings (no matching or clustering yet).
