"""Weather-normalized savings for home energy retrofits, with comparison groups (IPMVP Option C, ASHRAE Guideline 14)."""
from .baseline import METHODS, Baseline, fit_baseline
from .billing import BillingBaseline, bill_savings, bills_from_daily, combine_bills, fit_billing_baseline
from .fuels import kwh_equivalent_factor, total_energy_savings
from .metrics import cvrmse, effective_n, fractional_savings_uncertainty, lag1_autocorrelation, nmbe
from .program import ProgramResult, program_savings
from .quality import data_quality
from .report import render_report
from .savings import HomeResult, home_savings, load_defaults

__version__ = "0.4.0"
__all__ = [
    "METHODS",
    "Baseline",
    "BillingBaseline",
    "HomeResult",
    "ProgramResult",
    "__version__",
    "bill_savings",
    "bills_from_daily",
    "combine_bills",
    "cvrmse",
    "data_quality",
    "effective_n",
    "fit_baseline",
    "fit_billing_baseline",
    "fractional_savings_uncertainty",
    "home_savings",
    "kwh_equivalent_factor",
    "lag1_autocorrelation",
    "load_defaults",
    "nmbe",
    "program_savings",
    "render_report",
    "total_energy_savings",
]
