"""Run the NVIDIA DCF end to end and write everything to outputs/.

    python run_dcf.py
"""
from pathlib import Path

import pandas as pd

from dcf import assumptions as A
from dcf import model as M
from dcf import plots

ROOT = Path(__file__).parent
OUT = ROOT / "outputs"
OUT.mkdir(exist_ok=True)


def pct(x):
    return f"{x:.1%}"


def bn(x):
    return f"{x / 1000:,.1f}"


def main():
    hist = M.load_history(ROOT / "data" / "nvda_financials_fy2022_fy2026.csv")
    base_year = int(hist.index.max())

    # ---- cost of capital
    ke = M.cost_of_equity(A.RISK_FREE_RATE, A.BETA, A.EQUITY_RISK_PREMIUM)
    market_cap = A.SHARE_PRICE * A.DILUTED_SHARES
    wacc = M.wacc(ke, A.PRE_TAX_COST_OF_DEBT, A.TAX_RATE, market_cap, A.TOTAL_DEBT)

    net_cash = A.CASH_AND_ST_INVESTMENTS - A.TOTAL_DEBT
    kw = dict(net_cash=net_cash, shares=A.DILUTED_SHARES, valuation_date=A.VALUATION_DATE,
              tax_rate=A.TAX_RATE, da_pct=A.DA_PCT_REVENUE,
              capex_pct=A.CAPEX_PCT_REVENUE, nwc_pct=A.NWC_PCT_REVENUE)

    # ---- forecasts and valuations for each scenario
    forecasts, results = {}, {}
    for name, s in A.SCENARIOS.items():
        f = M.build_forecast(
            base_year, hist.loc[base_year, "revenue"], hist.loc[base_year, "nwc"],
            A.FY2027_REVENUE, A.FY2027_OPERATING_MARGIN, s["growth"], s["margin"],
            A.TAX_RATE, A.DA_PCT_REVENUE, A.CAPEX_PCT_REVENUE, A.NWC_PCT_REVENUE,
        )
        forecasts[name] = f
        results[name] = M.value_per_share(f, wacc, A.TERMINAL_GROWTH, **kw)

    base_f = forecasts[A.BASE_SCENARIO]
    base_r = results[A.BASE_SCENARIO]

    # ---- sensitivity and reverse DCF
    waccs = [round(wacc + o, 4) for o in A.SENS_WACC_OFFSETS]
    sens = M.sensitivity_table(base_f, waccs, A.SENS_GROWTH, **kw)
    implied = M.implied_wacc(base_f, A.SHARE_PRICE, A.TERMINAL_GROWTH, **kw)

    # ---- terminal-value cross-check: separate perpetuity WACC and explicit RONIC
    last = base_f.iloc[-1]
    ronic_base = M.implied_ronic(last, A.TERMINAL_GROWTH, A.TAX_RATE, A.DA_PCT_REVENUE,
                                 A.CAPEX_PCT_REVENUE, A.NWC_PCT_REVENUE)
    t_waccs = [*A.TERMINAL_WACC_GRID, wacc]
    ronics = [*A.TERMINAL_RONIC_GRID, ronic_base]
    tcheck = M.terminal_check_table(base_f, wacc, A.TERMINAL_GROWTH, t_waccs, ronics, **kw)
    faded = M.value_with_terminal(base_f, wacc, A.TERMINAL_GROWTH, wacc, ronic_base,
                                  terminal_margin=A.TERMINAL_MARGIN_FADED, **kw)

    # ---- files
    hist_cols = ["revenue", "revenue_growth", "gross_margin", "operating_margin",
                 "effective_tax_rate", "da_pct", "capex_pct", "nwc", "nwc_pct", "fcf"]
    hist[hist_cols].round(4).to_csv(OUT / "historical_ratios.csv")
    for name, f in forecasts.items():
        f.round(4).to_csv(OUT / f"forecast_{name}.csv")
    sens_out = sens.copy()
    sens_out.index = [pct(w) for w in sens_out.index]
    sens_out.columns = [pct(g) for g in sens_out.columns]
    sens_out.round(2).to_csv(OUT / "sensitivity_wacc_g.csv", index_label="WACC \\ g")
    tc_out = tcheck.copy()
    tc_out.index = [pct(w) for w in tc_out.index]
    tc_out.columns = [pct(r) for r in tc_out.columns]
    tc_out.round(2).to_csv(OUT / "terminal_value_check.csv",
                           index_label="terminal WACC \\ RONIC")

    scen = pd.DataFrame({
        n: {"value_per_share": r["value_per_share"],
            "upside_vs_price": r["value_per_share"] / A.SHARE_PRICE - 1,
            "enterprise_value_bn": r["enterprise_value"] / 1000,
            "tv_share_of_ev": r["tv_share_of_ev"],
            "fy2031_revenue_bn": forecasts[n]["revenue"].iloc[-1] / 1000,
            "fy2031_operating_margin": forecasts[n]["operating_margin"].iloc[-1]}
        for n, r in results.items()
    }).T
    scen.round(4).to_csv(OUT / "scenarios.csv")

    plots.sensitivity_heatmap(sens, A.SHARE_PRICE, wacc, A.TERMINAL_GROWTH,
                              OUT / "sensitivity_heatmap.png")
    plots.revenue_fcf_chart(hist, base_f, OUT / "revenue_fcf.png")

    # ---- console summary
    print(f"Cost of equity  {pct(ke)}  (rf {pct(A.RISK_FREE_RATE)} + beta {A.BETA:.2f} "
          f"x ERP {pct(A.EQUITY_RISK_PREMIUM)})")
    print(f"WACC            {pct(wacc)}  (debt weight {A.TOTAL_DEBT / (market_cap + A.TOTAL_DEBT):.2%})")
    print(f"Net cash        ${bn(net_cash)}bn   Diluted shares {A.DILUTED_SHARES:,}m\n")

    show = base_f[["revenue", "revenue_growth", "operating_margin", "nopat", "d_and_a",
                   "capex", "delta_nwc", "fcf"]].T
    fmt = show.copy().astype(object)
    for r in show.index:
        fmt.loc[r] = [pct(v) if r in ("revenue_growth", "operating_margin") else bn(v)
                      for v in show.loc[r]]
    fmt.columns = [f"FY{c}E" for c in fmt.columns]
    print("Base-case forecast (USD bn)\n" + fmt.to_string() + "\n")

    print(f"PV of FY2027-31 FCF   ${bn(base_r['pv_fcf'])}bn")
    print(f"PV of terminal value  ${bn(base_r['pv_terminal_value'])}bn "
          f"({pct(base_r['tv_share_of_ev'])} of EV; implied exit "
          f"{base_r['implied_exit_ev_ebitda']:.1f}x EBITDA)")
    print(f"Enterprise value      ${bn(base_r['enterprise_value'])}bn")
    print(f"Equity value          ${bn(base_r['equity_value'])}bn")
    print(f"Value per share       ${base_r['value_per_share']:.2f} vs price "
          f"${A.SHARE_PRICE:.2f} ({A.PRICE_DATE}) -> "
          f"{base_r['value_per_share'] / A.SHARE_PRICE - 1:+.1%}")
    print(f"Implied WACC at market price (g={pct(A.TERMINAL_GROWTH)}): {pct(implied)}\n")

    print("Scenarios")
    for n, r in results.items():
        print(f"  {n:<5} ${r['value_per_share']:>7.2f}  "
              f"({r['value_per_share'] / A.SHARE_PRICE - 1:+.0%})")
    print("\nSensitivity (value per share, USD)\n" + sens_out.round(0).to_string())

    print(f"\nTerminal-value cross-check (FY27-31 discounted at {pct(wacc)}, "
          f"g={pct(A.TERMINAL_GROWTH)})")
    print(f"Base perpetuity reinvests {pct(A.TERMINAL_GROWTH / ronic_base)} of NOPAT "
          f"-> implied RONIC {pct(ronic_base)}")
    print("Value per share, USD: terminal WACC (rows) x RONIC (columns)\n"
          + tc_out.round(0).to_string())
    print(f"Base terminal pair, margin {pct(A.TERMINAL_MARGIN_FADED)} instead of "
          f"{pct(last['operating_margin'])}: ${faded:.2f} "
          f"({faded / A.SHARE_PRICE - 1:+.0%})")


if __name__ == "__main__":
    main()
