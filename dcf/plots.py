"""Charts for the README: sensitivity heatmap and revenue / FCF bars."""
from __future__ import annotations

import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.patches import Rectangle

INK = "#191919"
INK_2 = "#666666"
GRID = "#e7e7e7"
AXIS = "#c2c2c2"
BLUE = "#257de0"
ORANGE = "#f47230"
BAND = "#f4f4f4"

# Diverging: red = model value below the share price, grey = at price, blue = above.
DIVERGING = LinearSegmentedColormap.from_list(
    "price_gap",
    ["#a52627", "#ec4647", "#f6b3b3", "#efefef", "#b6d5f8", "#519ced", "#1757ac"],
)

plt.rcParams.update({
    "svg.fonttype": "none",       # keep text as text so the SVG stays small
    "svg.hashsalt": "nvda-dcf",   # deterministic ids -> clean git diffs
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans"],
    "text.color": INK,
    "axes.labelcolor": INK_2,
    "xtick.color": INK_2,
    "ytick.color": INK_2,
})


def _save(fig, path):
    """Write both PNG (for slides) and SVG (text-based, used in the README)."""
    path = str(path)
    stem = path.rsplit(".", 1)[0]
    fig.savefig(stem + ".png", facecolor="white")
    fig.savefig(stem + ".svg", facecolor="white", metadata={"Date": None})
    plt.close(fig)
    _minify_svg(stem + ".svg")


def _minify_svg(path):
    """Drop metadata and no-ops, round coordinates, strip whitespace."""
    with open(path, encoding="utf-8") as fh:
        svg = fh.read()
    svg = re.sub(r"<metadata>.*?</metadata>\s*", "", svg, flags=re.S)
    svg = re.sub(r"(\d+\.\d{2})\d+", r"\1", svg)
    svg = re.sub(r' transform="rotate\(-0 [^"]*\)"', "", svg)     # no-op rotations
    svg = re.sub(r'<g id="[^"]*"/>\s*', "", svg)                   # empty groups
    svg = re.sub(r'd="([^"]*)"', lambda m: 'd="' + " ".join(m.group(1).split()) + '"', svg)
    svg = re.sub(r"\n\s+", "\n", svg)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(svg)


def sensitivity_heatmap(table, price: float, base_wacc: float, base_g: float, path: str):
    values = table.to_numpy(dtype=float)
    gap = values / price - 1
    lim = max(abs(gap.min()), abs(gap.max()))
    norm = Normalize(-lim, lim)

    fig, ax = plt.subplots(figsize=(8.2, 5.6), dpi=200)
    # Cells drawn as vector rectangles (not imshow) so the SVG has no embedded bitmap;
    # the inset leaves a thin white gap between cells.
    pad = 0.015
    for i in range(values.shape[0]):
        for j in range(values.shape[1]):
            ax.add_patch(Rectangle((j - 0.5 + pad, i - 0.5 + pad), 1 - 2 * pad, 1 - 2 * pad,
                                   facecolor=DIVERGING(norm(gap[i, j])), edgecolor="none"))
    ax.set_xlim(-0.5, values.shape[1] - 0.5)
    ax.set_ylim(values.shape[0] - 0.5, -0.5)

    for i in range(values.shape[0]):
        for j in range(values.shape[1]):
            strong = abs(norm(gap[i, j]) - 0.5) > 0.32
            colour = "white" if strong else INK
            ax.text(j, i - 0.12, f"${values[i, j]:,.0f}", ha="center", va="center",
                    fontsize=10.5, fontweight="bold", color=colour)
            p = round(gap[i, j] * 100)
            ax.text(j, i + 0.2, f"{p:+d}%" if p else "0%", ha="center", va="center",
                    fontsize=8.5, color=colour)

    bi = int(np.argmin(np.abs(table.index.to_numpy(dtype=float) - base_wacc)))
    bj = int(np.argmin(np.abs(table.columns.to_numpy(dtype=float) - base_g)))
    ax.add_patch(Rectangle((bj - 0.47, bi - 0.47), 0.94, 0.94, fill=False, ec=INK, lw=2.2,
                           zorder=5))

    ax.set_xticks(range(len(table.columns)), [f"{g:.1%}" for g in table.columns])
    ax.set_yticks(range(len(table.index)), [f"{w:.1%}" for w in table.index])
    ax.set_xlabel("Terminal growth rate", fontsize=10)
    ax.set_ylabel("WACC", fontsize=10)
    ax.tick_params(length=0, labelsize=9.5)
    for s in ax.spines.values():
        s.set_visible(False)

    fig.suptitle("NVIDIA DCF: value per share by WACC and terminal growth",
                 x=0.06, ha="left", fontsize=13, fontweight="bold")
    ax.set_title(
        f"Base case boxed. % = gap to share price of ${price:.2f}. "
        "Blue: model above price; red: below.",
        loc="left", fontsize=9, color=INK_2, pad=10,
    )
    fig.tight_layout()
    _save(fig, path)


def revenue_fcf_chart(history, forecast, path: str, label: str = "base case"):
    years = list(history.index) + list(forecast.index)
    rev = list(history["revenue"]) + list(forecast["revenue"])
    fcf = list(history["operating_cash_flow"] - history["capex"]) + list(forecast["fcf"])
    rev = np.array(rev) / 1000
    fcf = np.array(fcf) / 1000
    x = np.arange(len(years))
    w = 0.38

    fig, ax = plt.subplots(figsize=(9, 4.8), dpi=200)
    first_fc = len(history)
    ax.axvspan(first_fc - 0.5, len(years) - 0.5, color=BAND, zorder=0)
    ax.text(first_fc - 0.35, rev.max() * 1.02, f"Forecast ({label})", fontsize=9,
            color=INK_2, va="bottom")

    ax.bar(x - w / 2 - 0.01, rev, w, color=BLUE, label="Revenue", zorder=2)
    ax.bar(x + w / 2 + 0.01, fcf, w, color=ORANGE, label="Free cash flow", zorder=2)

    labels = [f"FY{str(y)[2:]}" + ("E" if i >= first_fc else "") for i, y in enumerate(years)]
    ax.set_xticks(x, labels, fontsize=9)
    ax.set_ylabel("USD bn", fontsize=9.5)
    ax.yaxis.grid(True, color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0, labelsize=9)
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.spines["bottom"].set_color(AXIS)
    ax.set_ylim(0, rev.max() * 1.12)
    ax.legend(loc="upper left", frameon=False, fontsize=9, ncol=2)
    fig.suptitle("NVIDIA revenue and free cash flow, FY2022 to FY2031E",
                 x=0.06, ha="left", fontsize=13, fontweight="bold")
    ax.set_title("Actuals from 10-K (FCF = operating cash flow - capex); "
                 "forecast FCF is unlevered", loc="left", fontsize=9, color=INK_2, pad=8)
    fig.tight_layout()
    _save(fig, path)
