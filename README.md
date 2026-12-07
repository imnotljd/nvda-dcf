# NVIDIA DCF valuation in Python

A five-year unlevered free-cash-flow DCF of NVIDIA (NASDAQ: NVDA) built from the FY2026 10-K, with a WACC × terminal-growth sensitivity table, bear/base/bull scenarios and a reverse DCF.

**Result (valuation date 6 Dec 2026):** base-case value **$148 per share** against a market price of **$138.81** (close, 4 Dec 2026), about **6% upside**. Bear case $64, bull case $221. Holding base-case cash flows fixed, the market price implies a WACC of **13.4%**, against the 12.7% used here.

![Sensitivity heatmap](outputs/sensitivity_heatmap.svg)

## Run it

```bash
pip install -r requirements.txt
python run_dcf.py      # prints the valuation, writes CSVs and charts (SVG + PNG) to outputs/
pytest -q              # 8 sanity checks (balance sheet ties, Gordon growth, reverse DCF)
```

Every input lives in [`dcf/assumptions.py`](dcf/assumptions.py); change a number and re-run.

## Method

1. **Data.** FY2022-FY2026 income statement, cash flow and balance sheet lines from NVIDIA's 10-K filings, entered by hand in [`data/nvda_financials_fy2022_fy2026.csv`](data/nvda_financials_fy2022_fy2026.csv) (USD m).
2. **Forecast.** FY2027E-FY2031E revenue and operating margin; D&A, capex and working capital as fixed shares of revenue. FCF = EBIT × (1 − tax) + D&A − capex − ΔNWC.
3. **Discounting.** CAPM cost of equity, market-value WACC, Gordon-growth terminal value. Cash flows are discounted from each fiscal year-end back to the valuation date.
4. **Bridge.** Enterprise value + net cash (FY2026 10-K) ÷ diluted shares.
5. **Sensitivity.** WACC (base ±3 points) × terminal growth (2-4%), plus scenarios and the implied WACC at the market price.

## Key assumptions

| Input | Value | Basis |
|---|---|---|
| FY2027E revenue | $423.6bn (+96%) | Q1-Q3 reported ($293.6bn) + Q4 guidance ($130bn) |
| FY2028E-31E growth | +60%, +20%, +5%, 0% | Below management's ~75% FY2028 guide and ~$700bn consensus; plateau after FY2029 |
| Operating margin | 65% → 52% by FY2031 | FY2027 run-rate ~65%; fades for pricing pressure and competition |
| Tax rate | 15% | FY2026 effective rate 15.1% |
| D&A / capex / NWC | 1.2% / 3.0% / 15% of revenue | FY2024-FY2026 history |
| Risk-free rate | 5.07% | US 10-year Treasury, early Dec 2026 |
| Beta | 1.81 | Raw 5y monthly beta 2.21, Blume-adjusted |
| Equity risk premium | 4.23% | Damodaran implied ERP, start of 2026 |
| WACC | 12.7% | Debt is 0.25% of capital, so WACC ≈ cost of equity |
| Terminal growth | 3.0% | Below the risk-free rate |
| Net cash | $54.1bn | Cash + marketable securities $62.6bn − debt $8.5bn |
| Diluted shares | 24,459m | Year-end shares + dilution implied by FY2026 diluted vs basic count |

## Base-case forecast (USD bn)

| | FY27E | FY28E | FY29E | FY30E | FY31E |
|---|---|---|---|---|---|
| Revenue | 423.6 | 677.8 | 813.3 | 854.0 | 854.0 |
| Operating margin | 65% | 64% | 60% | 56% | 52% |
| NOPAT | 234.0 | 368.7 | 414.8 | 406.5 | 377.5 |
| Free cash flow | 194.8 | 318.4 | 379.8 | 385.0 | 362.1 |

PV of FY27-31 FCF $1,246bn + PV of terminal value $2,313bn = EV $3,560bn; + net cash = equity $3,614bn.

![Revenue and FCF](outputs/revenue_fcf.svg)

## Conclusions

- **The model does not show a large mispricing.** Base case is 6% ($9) above the price; across the sensitivity grid the value runs from $110 to $237. Around the base case, one point of WACC moves value by $13-16 per share, more than that gap.
- **The discount rate and life after FY2029 matter most.** Terminal value is 65% of EV. The market price is consistent with base-case cash flows at a 13.4% WACC, or with a lower WACC plus a downturn somewhere between the base and bear paths.
- **The terminal assumptions are not aggressive.** At 12.7% / 3% the terminal value equals 8.4× final-year EBITDA, low for a business still earning 50%+ operating margins.
- **Main risks behind the bear case:** a digestion phase in AI data-centre capex (two years of falling revenue), margin pressure from custom accelerators, US export controls (Q4 FY2027 guidance excludes China data-centre compute), and governance risk after the CEO's resignation and reinstatement in November 2026.

## Limitations

- FY2027 is mostly reported but is treated as forecast year 1 so the bridge starts from the audited 10-K balance sheet; FY2027 buybacks are treated as value-neutral.
- Strategic equity stakes (non-marketable investments) are left out of net cash, a conservative choice.
- Stock-based compensation is treated as a real cost (EBIT is GAAP), so diluted shares are not grown further.
- The raw beta reflects an unusually volatile five years; the Blume adjustment only partly corrects for that.

## Sources

- NVIDIA Form 10-K, fiscal year ended 25 Jan 2026 (SEC EDGAR, accession 0001045810-26-000021) and earlier 10-Ks for FY2022-FY2025
- NVIDIA Q1 and Q3 fiscal 2027 results press releases (May and Nov 2026)
- FRED series DGS10 (10-year Treasury yield); Damodaran, *The Price of Risk* (2026); Yahoo Finance beta; NVIDIA investor relations stock quote

## Repository layout

```
data/        10-K extract (CSV)
dcf/         assumptions.py, model.py, plots.py
outputs/     generated CSVs and charts
tests/       pytest checks
run_dcf.py   entry point
```

*Student project for learning purposes; not investment advice.*
