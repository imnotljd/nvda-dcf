from pathlib import Path

import pytest

from dcf import assumptions as A
from dcf import model as M

DATA = Path(__file__).parents[1] / "data" / "nvda_financials_fy2022_fy2026.csv"


@pytest.fixture(scope="module")
def hist():
    return M.load_history(DATA)


@pytest.fixture(scope="module")
def kw():
    return dict(net_cash=A.CASH_AND_ST_INVESTMENTS - A.TOTAL_DEBT, shares=A.DILUTED_SHARES,
                valuation_date=A.VALUATION_DATE, tax_rate=A.TAX_RATE,
                da_pct=A.DA_PCT_REVENUE, capex_pct=A.CAPEX_PCT_REVENUE,
                nwc_pct=A.NWC_PCT_REVENUE)


def make_forecast(hist, scenario="base"):
    s = A.SCENARIOS[scenario]
    return M.build_forecast(2026, hist.loc[2026, "revenue"], hist.loc[2026, "nwc"],
                            A.FY2027_REVENUE, A.FY2027_OPERATING_MARGIN, s["growth"],
                            s["margin"], A.TAX_RATE, A.DA_PCT_REVENUE,
                            A.CAPEX_PCT_REVENUE, A.NWC_PCT_REVENUE)


def test_balance_sheet_ties_out(hist):
    parts = ["cash_and_st_investments", "accounts_receivable", "inventory",
             "prepaid_and_other_current"]
    assert (hist[parts].sum(axis=1) == hist["total_current_assets"]).all()


def test_model_fcf_close_to_reported(hist):
    # Unlevered FCF should sit within 5% of reported OCF - capex in FY2026.
    reported = hist.loc[2026, "operating_cash_flow"] - hist.loc[2026, "capex"]
    assert hist.loc[2026, "fcf"] == pytest.approx(reported, rel=0.05)


def test_fy2027_revenue_pinned(hist):
    f = make_forecast(hist)
    assert f.loc[2027, "revenue"] == A.FY2027_REVENUE
    assert len(f) == 5


def test_gordon_growth_single_flow(hist, kw):
    # Terminal value is FCF_{T+1} / (WACC - g).
    f = make_forecast(hist)
    r = M.value_per_share(f, 0.10, 0.03, **kw)
    assert r["terminal_value"] == pytest.approx(r["terminal_fcf"] / 0.07)


def test_value_falls_as_wacc_rises(hist, kw):
    f = make_forecast(hist)
    vals = [M.value_per_share(f, w, 0.03, **kw)["value_per_share"] for w in (0.09, 0.12, 0.15)]
    assert vals[0] > vals[1] > vals[2]


def test_scenarios_ordered(hist, kw):
    v = {s: M.value_per_share(make_forecast(hist, s), 0.12, 0.03, **kw)["value_per_share"]
         for s in A.SCENARIOS}
    assert v["bear"] < v["base"] < v["bull"]


def test_implied_wacc_recovers_price(hist, kw):
    f = make_forecast(hist)
    w = M.implied_wacc(f, A.SHARE_PRICE, 0.03, **kw)
    assert M.value_per_share(f, w, 0.03, **kw)["value_per_share"] == pytest.approx(A.SHARE_PRICE)


def test_value_driver_reproduces_base(hist, kw):
    # Terminal WACC = base WACC and RONIC = the base-implied RONIC must give back
    # the base value, so the cross-check differs from the base only by its inputs.
    f = make_forecast(hist)
    ronic = M.implied_ronic(f.iloc[-1], 0.03, A.TAX_RATE, A.DA_PCT_REVENUE,
                            A.CAPEX_PCT_REVENUE, A.NWC_PCT_REVENUE)
    base = M.value_per_share(f, 0.12, 0.03, **kw)["value_per_share"]
    assert M.value_with_terminal(f, 0.12, 0.03, 0.12, ronic, **kw) == pytest.approx(base)


def test_terminal_check_directions(hist, kw):
    # Lower perpetuity WACC and higher RONIC both raise value.
    t = M.terminal_check_table(make_forecast(hist), 0.12, 0.03, [0.10, 0.12], [0.15, 0.30], **kw)
    assert t.loc[0.10, 0.15] > t.loc[0.12, 0.15]
    assert t.loc[0.12, 0.30] > t.loc[0.12, 0.15]


def test_wacc_below_growth_rejected(hist, kw):
    with pytest.raises(ValueError):
        M.value_per_share(make_forecast(hist), 0.03, 0.03, **kw)
