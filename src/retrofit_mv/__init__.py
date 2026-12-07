"""Weather-normalized savings for home energy retrofits, with comparison groups (IPMVP Option C, ASHRAE Guideline 14)."""
from .baseline import METHODS, Baseline, fit_baseline
from .metrics import cvrmse, effective_n, fractional_savings_uncertainty, lag1_autocorrelation, nmbe
from .program import ProgramResult, program_savings
from .report import render_report
from .savings import HomeResult, home_savings, load_defaults

__version__ = "0.1.0"
__all__ = [
    "METHODS",
    "Baseline",
    "HomeResult",
    "ProgramResult",
    "__version__",
    "cvrmse",
    "effective_n",
    "fit_baseline",
    "fractional_savings_uncertainty",
    "home_savings",
    "lag1_autocorrelation",
    "load_defaults",
    "nmbe",
    "program_savings",
    "render_report",
]
