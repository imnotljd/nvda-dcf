"""Unlevered free-cash-flow DCF for NVIDIA.

Pipeline: history -> 5-year forecast -> WACC -> terminal value -> per-share value.
All money in USD millions; per-share figures in USD.
"""
from __future__ import annotations

import pandas as pd
from scipy.optimize import brentq


# --------------------------------------------------------------------------- history
def load_history(path: str) -> pd.DataFrame:
    """Read the 10-K extract and add the ratios the forecast is built on."""
    h = pd.read_csv(path, index_col="fiscal_year")
    h["revenue_growth"] = h["revenue"].pct_change()
    h["gross_margin"] = h["gross_profit"] / h["revenue"]
    h["operating_margin"] = h["operating_income"] / h["revenue"]
    h["effective_tax_rate"] = h["income_tax"] / h["pretax_income"]
    h["da_pct"] = h["d_and_a"] / h["revenue"]
    h["capex_pct"] = h["capex"] / h["revenue"]
    # Operating working capital: strip cash, marketable securities and debt out of
    # the current balance-sheet lines so that only trading items remain.
    h["nwc"] = (h["total_current_assets"] - h["cash_and_st_investments"]) - (
        h["total_current_liabilities"] - h["short_term_debt"]
    )
    h["nwc_pct"] = h["nwc"] / h["revenue"]
    h["delta_nwc"] = h["nwc"].diff()
    # Historical unlevered FCF on the same definition as the forecast.
    h["nopat"] = h["operating_income"] * (1 - h["effective_tax_rate"].clip(lower=0))
    h["fcf"] = h["nopat"] + h["d_and_a"] - h["capex"] - h["delta_nwc"]
    return h


# ------------------------------------------------------------------ cost of capital
def cost_of_equity(risk_free: float, beta: float, erp: float) -> float:
    return risk_free + beta * erp


def wacc(
    cost_equity: float,
    pre_tax_cost_debt: float,
    tax_rate: float,
    equity_value: float,
    debt_value: float,
) -> float:
    """Market-value weighted average cost of capital."""
    total = equity_value + debt_value
    return (equity_value / total) * cost_equity + (debt_value / total) * pre_tax_cost_debt * (
        1 - tax_rate
    )


# ------------------------------------------------------------------------- forecast
def build_forecast(
    base_year: int,
    base_revenue: float,
    base_nwc: float,
    first_year_revenue: float,
    first_year_margin: float,
    growth: list[float],
    margin: list[float],
    tax_rate: float,
    da_pct: float,
    capex_pct: float,
    nwc_pct: float,
) -> pd.DataFrame:
    """Five forecast years: year 1 pinned to reported + guided revenue, years 2-5 driven
    by the scenario's growth and margin paths."""
    years = list(range(base_year + 1, base_year + 2 + len(growth)))
    revenue = [first_year_revenue]
    for g in growth:
        revenue.append(revenue[-1] * (1 + g))
    margins = [first_year_margin, *margin]

    f = pd.DataFrame(index=pd.Index(years, name="fiscal_year"))
    f["revenue"] = revenue
    f["revenue_growth"] = f["revenue"].pct_change()
    f.loc[years[0], "revenue_growth"] = first_year_revenue / base_revenue - 1
    f["operating_margin"] = margins
    f["operating_income"] = f["revenue"] * f["operating_margin"]
    f["taxes"] = f["operating_income"] * tax_rate
    f["nopat"] = f["operating_income"] - f["taxes"]
    f["d_and_a"] = f["revenue"] * da_pct
    f["capex"] = f["revenue"] * capex_pct
    f["nwc"] = f["revenue"] * nwc_pct
    f["delta_nwc"] = f["nwc"].diff()
    f.loc[years[0], "delta_nwc"] = f.loc[years[0], "nwc"] - base_nwc
    f["fcf"] = f["nopat"] + f["d_and_a"] - f["capex"] - f["delta_nwc"]
    return f


# ------------------------------------------------------------------------ valuation
def discount_periods(fiscal_years, valuation_date: str) -> pd.Series:
    """Years from the valuation date to each fiscal year-end (NVIDIA's year ends late
    January; 31 Jan is used). Cash flows are discounted from year-end."""
    vd = pd.Timestamp(valuation_date)
    return pd.Series(
        [(pd.Timestamp(f"{fy}-01-31") - vd).days / 365.25 for fy in fiscal_years],
        index=fiscal_years,
    )


def terminal_fcf(last: pd.Series, g: float, tax_rate: float, da_pct: float,
                 capex_pct: float, nwc_pct: float) -> float:
    """Normalised first post-forecast year: revenue grows at g, final-year margin holds,
    and working capital is rebuilt at g (not at the last forecast year's growth)."""
    rev_next = last["revenue"] * (1 + g)
    nopat = rev_next * last["operating_margin"] * (1 - tax_rate)
    reinvest = rev_next * (capex_pct - da_pct) + nwc_pct * (rev_next - last["revenue"])
    return nopat - reinvest


def value_per_share(
    forecast: pd.DataFrame,
    discount_rate: float,
    g: float,
    net_cash: float,
    shares: float,
    valuation_date: str,
    tax_rate: float,
    da_pct: float,
    capex_pct: float,
    nwc_pct: float,
) -> dict:
    if discount_rate <= g:
        raise ValueError("WACC must exceed terminal growth")
    t = discount_periods(forecast.index, valuation_date)
    df = 1 / (1 + discount_rate) ** t
    pv_fcf = float((forecast["fcf"] * df).sum())

    last = forecast.iloc[-1]
    fcf_next = terminal_fcf(last, g, tax_rate, da_pct, capex_pct, nwc_pct)
    tv = fcf_next / (discount_rate - g)
    pv_tv = tv * df.iloc[-1]

    ev = pv_fcf + pv_tv
    equity = ev + net_cash
    return {
        "pv_fcf": pv_fcf,
        "terminal_fcf": fcf_next,
        "terminal_value": tv,
        "pv_terminal_value": pv_tv,
        "enterprise_value": ev,
        "equity_value": equity,
        "value_per_share": equity / shares,
        "tv_share_of_ev": pv_tv / ev,
        "implied_exit_ev_ebitda": tv / (last["operating_income"] + last["d_and_a"]),
        "discount_factors": df,
    }


def implied_ronic(last: pd.Series, g: float, tax_rate: float, da_pct: float,
                  capex_pct: float, nwc_pct: float) -> float:
    """Return on new invested capital implied by the base terminal FCF:
    growth / reinvestment rate, where reinvestment = NOPAT - FCF in year T+1."""
    rev_next = last["revenue"] * (1 + g)
    nopat = rev_next * last["operating_margin"] * (1 - tax_rate)
    reinvest = nopat - terminal_fcf(last, g, tax_rate, da_pct, capex_pct, nwc_pct)
    return g / (reinvest / nopat)


def value_with_terminal(
    forecast: pd.DataFrame,
    discount_rate: float,
    g: float,
    terminal_wacc: float,
    ronic: float,
    net_cash: float,
    shares: float,
    valuation_date: str,
    tax_rate: float,
    terminal_margin: float | None = None,
    **_,
) -> float:
    """Per-share value with the terminal value set by the value-driver formula
    NOPAT_{T+1} x (1 - g / RONIC) / (terminal WACC - g).

    The explicit years and the terminal value are still discounted to today at
    `discount_rate`; only the perpetuity itself uses `terminal_wacc`. With
    terminal_wacc = discount_rate and ronic = implied_ronic(...) this reproduces
    value_per_share exactly."""
    if terminal_wacc <= g:
        raise ValueError("terminal WACC must exceed terminal growth")
    t = discount_periods(forecast.index, valuation_date)
    df = 1 / (1 + discount_rate) ** t
    pv_fcf = float((forecast["fcf"] * df).sum())

    last = forecast.iloc[-1]
    margin = last["operating_margin"] if terminal_margin is None else terminal_margin
    nopat_next = last["revenue"] * (1 + g) * margin * (1 - tax_rate)
    tv = nopat_next * (1 - g / ronic) / (terminal_wacc - g)
    return (pv_fcf + tv * df.iloc[-1] + net_cash) / shares


def terminal_check_table(forecast, discount_rate, g, terminal_waccs, ronics, **kw):
    """Per-share value on a terminal WACC (rows) x RONIC (columns) grid; the explicit
    forecast and its discount rate are held at the base case."""
    out = pd.DataFrame(index=pd.Index(terminal_waccs, name="terminal_wacc"),
                       columns=pd.Index(ronics, name="ronic"), dtype=float)
    for tw in terminal_waccs:
        for r in ronics:
            out.loc[tw, r] = value_with_terminal(forecast, discount_rate, g, tw, r, **kw)
    return out


def sensitivity_table(forecast, waccs, growths, **kw) -> pd.DataFrame:
    """Per-share value on a WACC (rows) x terminal growth (columns) grid."""
    out = pd.DataFrame(index=pd.Index(waccs, name="wacc"),
                       columns=pd.Index(growths, name="terminal_growth"), dtype=float)
    for w in waccs:
        for g in growths:
            out.loc[w, g] = value_per_share(forecast, w, g, **kw)["value_per_share"]
    return out


def implied_wacc(forecast, price: float, g: float, lo: float = 0.04, hi: float = 0.40,
                 **kw) -> float:
    """Reverse DCF: the discount rate at which model value equals the share price."""
    return brentq(lambda w: value_per_share(forecast, w, g, **kw)["value_per_share"] - price,
                  max(lo, g + 1e-4), hi)
