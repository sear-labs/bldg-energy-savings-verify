"""Write examples/example_report.md from simulated homes (no real data): 15 treated, 15 comparison,
a true 12% saving, and a 6% rise in everyone's use from January 2025 (a non-routine event)."""
from pathlib import Path

from bldg_energy_savings_verify import home_savings, program_savings, render_report
from bldg_energy_savings_verify.synth import simulate_fleet

START, END = "2024-09-01", "2024-09-30"
_, homes, _ = simulate_fleet(n_treat=15, n_comp=15, saving=0.12, nre_date="2025-01-01", nre_shift=0.06, seed=4)
res = [home_savings(d, START, END, home_id=h, arm=arm, method="degree_day") for h, (arm, d) in homes.items()]
pr = program_savings(res)
out = Path(__file__).with_name("example_report.md")
out.write_text(render_report("Simulated pilot (known truth: 12% saving, 6% fleet-wide rise)", res, pr,
                             method="degree_day", price_per_kwh=0.22), encoding="utf-8")
print(f"baseline-only mean {pr.mean_pct:.1f}%, comparison-group {pr.did_pct:.1f}%  -> {out.name}")
