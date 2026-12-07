"""All model inputs in one place. Money in USD millions unless noted.

Edit this file to change the valuation; run_dcf.py reads nothing else.
"""

# --- Valuation date and market data -----------------------------------------
VALUATION_DATE = "2026-12-06"
SHARE_PRICE = 138.81          # NVDA close, 4 Dec 2026 (last close before valuation date)
PRICE_DATE = "2026-12-04"

# --- Balance-sheet bridge: FY2026 10-K (period ended 25 Jan 2026) -----------
CASH_AND_ST_INVESTMENTS = 62_556   # cash & equivalents 10,605 + marketable securities 51,951
TOTAL_DEBT = 8_468                 # short-term 999 + long-term 7,469 (operating leases excluded:
                                   # their cost is already inside operating income)
# Year-end basic shares (24,304m) + dilution from RSUs/options, taken as the gap between
# FY2026 weighted-average diluted (24,514m) and basic (24,359m) shares.
DILUTED_SHARES = 24_304 + (24_514 - 24_359)

# --- Cost of capital (CAPM) ----------------------------------------------
RISK_FREE_RATE = 0.0507       # US 10-year Treasury, early Dec 2026
RAW_BETA = 2.21               # 5-year monthly regression beta vs S&P 500 (Yahoo Finance, 2026)
BETA = 0.67 * RAW_BETA + 0.33 # Blume adjustment: pulls the raw estimate toward 1
EQUITY_RISK_PREMIUM = 0.0423  # Damodaran implied US ERP, start of 2026
PRE_TAX_COST_OF_DEBT = 0.054  # ~35bp over Treasuries for an AA- issuer
TAX_RATE = 0.15               # FY2026 effective rate was 15.1%; FY2025 13.3%

# --- Terminal value ------------------------------------------------------------
TERMINAL_GROWTH = 0.03        # long-run nominal growth; must stay below the risk-free rate

# --- Operating drivers (share of revenue), held flat over the forecast ------
DA_PCT_REVENUE = 0.012        # FY2026 1.3%; trailing 12m to Oct-2026 1.2%
CAPEX_PCT_REVENUE = 0.030     # FY2026 2.8%; management guided capex higher for FY2027
NWC_PCT_REVENUE = 0.15        # operating working capital has sat at 14.5-16.5% since FY2023

# --- Revenue and margin paths -----------------------------------------------
# FY2027 (year ending Jan-2027) is ~90% reported: Q1 81.6bn + Q2 96.2bn + Q3 115.8bn
# + Q4 guidance 130.0bn. It is pinned, not a free assumption.
FY2027_REVENUE = 81_615 + 96_200 + 115_800 + 130_000
FY2027_OPERATING_MARGIN = 0.65   # Q1-Q3 GAAP operating margin 65.6-66.9%; Q4 guide ~63%

# Growth for FY2028-FY2031 and operating margin for FY2028-FY2031.
# Base sits below management's ~75% FY2028 guide and below consensus (~$700bn FY2028).
SCENARIOS = {
    "bear": {
        "growth": [0.35, -0.15, -0.20, 0.00],   # AI capex digestion: two down years
        "margin": [0.60, 0.50, 0.42, 0.38],
    },
    "base": {
        "growth": [0.60, 0.20, 0.05, 0.00],     # haircut to guidance, then plateau
        "margin": [0.64, 0.60, 0.56, 0.52],     # pricing pressure from custom ASICs / AMD
    },
    "bull": {
        "growth": [0.75, 0.35, 0.12, 0.06],     # guidance delivered, slower fade
        "margin": [0.66, 0.65, 0.63, 0.60],
    },
}
BASE_SCENARIO = "base"

# --- Terminal-value cross-check ----------------------------------------------
# The base terminal value keeps the explicit-period WACC (beta 1.81) forever and lets
# fixed capex/NWC ratios set reinvestment, which works out at ~5% of NOPAT for 3%
# growth: an implied ~59% return on new capital. The cross-check prices the
# perpetuity with its own discount rate and an explicit RONIC (reinvestment = g/RONIC).
MATURE_BETA = 1.0
TERMINAL_WACC_GRID = [RISK_FREE_RATE + MATURE_BETA * EQUITY_RISK_PREMIUM, 0.10, 0.11, 0.12]
TERMINAL_RONIC_GRID = [0.15, 0.20, 0.30]
# The base WACC row and the base-implied RONIC column are appended by run_dcf.py.
# Margin check: FY2031 margin is still falling 4 points a year; this re-prices the
# perpetuity with one more year of fade.
TERMINAL_MARGIN_FADED = 0.48

# --- Sensitivity grid -----------------------------------------------------
# WACC rows are centred on the computed base WACC: base +/- 1pt, 2pt, 3pt.
SENS_WACC_OFFSETS = [-0.03, -0.02, -0.01, 0.0, 0.01, 0.02, 0.03]
SENS_GROWTH = [0.020, 0.025, 0.030, 0.035, 0.040]
