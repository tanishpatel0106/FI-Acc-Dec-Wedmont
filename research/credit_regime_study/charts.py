"""Deck charts for the credit-regime study. Reads output/results.json and portfolio-level/public series only."""
import json
from pathlib import Path

import matplotlib
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

matplotlib.use("Agg")
HERE = Path(__file__).resolve().parent
OUT = HERE / "output"
FIG = HERE / "figures"
FIG.mkdir(exist_ok=True)
res = json.loads((OUT / "results.json").read_text())
ps = pd.read_parquet(OUT / "portfolio_series.parquet")
sig = pd.read_parquet(OUT / "public_signals.parquet")

BG = "#F7F6F2"
INK = "#1B2433"
BODY = "#4A5260"
GRID = "#DCDDD8"
NAVY = "#14213D"
BLUE = "#3D78B8"
OCHRE = "#B7792B"
SAND = "#D9B77E"
GREY = "#9AA1AC"
SLATE = "#5E6B7D"
COL = {"treasury": "#A3AAB5", "static": NAVY, "credit_heavy": OCHRE, "regime": BLUE, "volman": SLATE, "value": "#7A4E1D"}
NAME = {"treasury": "Treasury only", "static": "Static core (50% credit)", "credit_heavy": "Credit heavy (50 IG / 50 HY)",
        "regime": "Spread-regime rule", "volman": "Vol-managed credit", "value": "Spread-value tilt (post-hoc)"}
REG_COL = {"Recovery": "#CFDDEE", "Expansion": "#ECEAE3", "Late cycle": "#F1DDB8", "Stress": "#E6BFA6"}

plt.rcParams.update({
    "font.family": "Helvetica Neue", "font.size": 10.5, "axes.facecolor": BG, "figure.facecolor": BG,
    "savefig.facecolor": BG, "axes.edgecolor": GRID, "axes.labelcolor": BODY, "xtick.color": BODY,
    "ytick.color": BODY, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.spines.top": False,
    "axes.spines.right": False, "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlecolor": INK,
    "axes.titlelocation": "left", "legend.frameon": False, "legend.fontsize": 9.5, "xtick.labelsize": 9.5,
    "ytick.labelsize": 9.5, "axes.labelsize": 10,
})
DPI = 200


def fig(wpx, hpx, **kw):
    return plt.subplots(figsize=(wpx / DPI, hpx / DPI), dpi=DPI, **kw)


def save(f, name):
    f.savefig(FIG / name, dpi=DPI, bbox_inches="tight", pad_inches=0.06)
    plt.close(f)


def pct(x, _=None):
    return f"{x:.0f}%"


# ---------------------------------------------------------------- F1 thesis: forward returns by spread tercile
def f1():
    tr = res["forward_by_spread_tercile_trace"]
    lh = res["long_history"]["forward_by_tercile_proxy_1963_2002"]
    keys = ["Tight (bottom third)", "Middle", "Wide (top third)"]
    lab = ["Tight\n(bottom third)", "Middle", "Wide\n(top third)"]
    f, ax = fig(1060, 700)
    x = np.arange(3)
    w = 0.26
    series = [("IG, TRACE 2003–24", [tr[k]["ig_fwd12"] for k in keys], NAVY),
              ("HY, TRACE 2003–24", [tr[k]["hy_fwd12"] for k in keys], BLUE),
              ("Baa proxy, 1963–2002", [lh[k]["fwd12"] for k in keys], OCHRE)]
    for i, (n, v, c) in enumerate(series):
        b = ax.bar(x + (i - 1) * w, np.array(v) * 100, w * 0.92, color=c, label=n, zorder=3)
        for r, val in zip(b, v):
            ax.text(r.get_x() + r.get_width() / 2, val * 100 + (0.3 if val >= 0 else -1.6), f"{val * 100:.1f}",
                    ha="center", va="bottom", fontsize=9, color=INK)
    ax.axhline(0, color=INK, lw=0.8)
    ax.set_xticks(x, lab)
    ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(4))
    ax.yaxis.set_major_formatter(pct)
    ax.set_ylabel("Next-12-month excess return over\nduration-matched Treasuries")
    ax.set_xlabel("Baa – 10Y spread percentile vs trailing 10 years, at signal date")
    ax.legend(loc="upper left")
    ax.grid(axis="x", visible=False)
    f.tight_layout()
    save(f, "f1_forward_by_tercile.png")


# ---------------------------------------------------------------- F2 regimes timeline
def shade(ax, reg, start):
    r = reg.dropna().loc[start:]
    cur, s0 = None, None
    for t, g in r.items():
        if g != cur:
            if cur is not None:
                ax.axvspan(s0, t, color=REG_COL[cur], lw=0, zorder=0)
            cur, s0 = g, t
    ax.axvspan(s0, r.index[-1] + pd.offsets.MonthEnd(1), color=REG_COL[cur], lw=0, zorder=0)


def f2():
    s = sig.loc["1990-01-31":]
    f, axs = fig(1150, 720, nrows=3, sharex=True, gridspec_kw={"height_ratios": [2.2, 1, 1]})
    ax = axs[0]
    shade(ax, s["regime_obs"], "1990-01-31")
    ax.plot(s.index, s["spread"] * 100, color=NAVY, lw=1.4, zorder=3)
    rec = s["usrec"].fillna(0)
    for t in rec.index[rec > 0]:
        ax.axvspan(t - pd.offsets.MonthEnd(1), t, ymin=0.0, ymax=0.035, color=INK, lw=0, zorder=4)
    ax.set_title("Baa – 10Y Treasury spread (%) · shading = regime · black ticks = NBER recession", fontsize=9.5)
    ax.set_ylim(0.6, 7.6)
    for name, t, y in [("GFC", "2011-03-31", 5.3), ("COVID", "2020-03-31", 3.75), ("2022", "2022-09-30", 2.65),
                       ("Energy", "2016-01-31", 3.85), ("2001–02", "2002-10-31", 4.0), ("LTCM", "1998-10-31", 2.85)]:
        ax.annotate(name, (pd.Timestamp(t), y), fontsize=8.5, color=INK, ha="center")
    from matplotlib.patches import Patch
    hs = [Patch(color=REG_COL[g], label=f"{g}") for g in ["Recovery", "Expansion", "Late cycle", "Stress"]]
    ax.legend(handles=hs, loc="upper left", ncol=4, fontsize=8.5, handlelength=1.2, columnspacing=1.0,
              bbox_to_anchor=(0.0, 1.0), facecolor=BG, framealpha=0.92, frameon=True, edgecolor=BG)
    ax.grid(axis="x", visible=False)
    axs[1].plot(s.index, s["vix"], color=SLATE, lw=1.1)
    axs[1].set_title("VIX, month-end", fontsize=9.5)
    axs[1].set_ylim(0, 65)
    axs[2].plot(s.index, s["y10"] * 100, color=NAVY, lw=1.2, label="10Y Treasury yield")
    axs[2].plot(s.index, s["slope"] * 100, color=OCHRE, lw=1.2, label="10Y – 3M slope")
    axs[2].axhline(0, color=INK, lw=0.6)
    axs[2].set_title("Rates (%): 10Y Treasury yield (navy) and 10Y – 3M slope (ochre)", fontsize=9.5)
    axs[2].set_ylim(-2.5, 9.5)
    axs[2].xaxis.set_major_locator(mdates.YearLocator(5))
    axs[2].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    for a in axs[1:]:
        a.grid(axis="x", visible=False)
    f.tight_layout(h_pad=0.6)
    save(f, "f2_regimes_timeline.png")


# ---------------------------------------------------------------- F3 regime-conditional excess returns
def f3():
    rc = res["regime_conditional"]
    regs = ["Recovery", "Expansion", "Late cycle", "Stress"]
    desc = {"Recovery": "wide, tightening", "Expansion": "tight, tightening", "Late cycle": "tight, widening",
            "Stress": "wide, widening"}
    f, ax = fig(640, 720)
    y = np.arange(4)[::-1]
    h = 0.36
    for j, (a, c, lab) in enumerate([("ig_credit", NAVY, "IG"), ("hy_credit", BLUE, "HY")]):
        v = np.array([rc[g][a + "_hedged"] for g in regs]) * 100
        se = np.array([rc[g][a + "_hedged_se"] for g in regs]) * 100
        yy = y + (0.5 - j) * h
        ax.barh(yy, v, h * 0.9, color=c, label=lab, zorder=3)
        ax.errorbar(v, yy, xerr=1.96 * se, fmt="none", ecolor=INK, elinewidth=0.9, capsize=2.5, zorder=4)
    ax.axvline(0, color=INK, lw=0.8)
    ax.set_yticks(y, [f"{g}\n{desc[g]}\nn = {rc[g]['n']} mo" for g in regs], fontsize=9)
    ax.xaxis.set_major_formatter(pct)
    ax.set_xlabel("Next-month excess return, annualized\n(duration-hedged; bars = 95% CI)")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2)
    ax.grid(axis="y", visible=False)
    f.tight_layout()
    save(f, "f3_regime_conditional.png")


# ---------------------------------------------------------------- F4 cumulative, drawdown, rolling Sharpe
def f4():
    keys = ["treasury", "static", "credit_heavy", "volman", "regime"]
    f, axs = fig(1000, 680, nrows=3, sharex=True, gridspec_kw={"height_ratios": [2.4, 1, 1]})
    for k in keys:
        r = ps["net_" + k]
        w = (1 + r).cumprod()
        lw = 2.0 if k == "regime" else 1.3
        ls = "--" if k == "volman" else "-"
        axs[0].plot(w.index, w, color=COL[k], lw=lw, ls=ls, label=NAME[k])
        dd = w / w.cummax() - 1
        axs[1].plot(dd.index, dd * 100, color=COL[k], lw=lw * 0.8, ls=ls)
    axs[0].set_yscale("log")
    axs[0].set_yticks([1, 1.5, 2, 3, 4])
    axs[0].minorticks_off()
    axs[0].get_yaxis().set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.1f}×"))
    axs[0].set_title("Growth of $1, net of costs (log scale)", fontsize=10)
    axs[0].legend(loc="upper left", fontsize=8.2, ncol=2, columnspacing=1.0, handlelength=1.6)
    axs[0].set_ylim(0.9, 11.0)
    axs[1].set_title("Drawdown (%)", fontsize=10)
    axs[1].yaxis.set_major_formatter(pct)
    rf = (ps["net_static"] * 0)  # placeholder index
    _ = rf
    ex_r = ps["net_regime"] - ps["net_static"]
    roll = ex_r.rolling(36).mean() / ex_r.rolling(36).std() * np.sqrt(12)
    sr = {}
    tb = res["metrics"]
    _ = tb
    for k in ["regime", "static"]:
        sr[k] = ps["net_" + k]
    axs[2].axhline(0, color=INK, lw=0.6)
    axs[2].fill_between(roll.index, roll, 0, where=roll >= 0, color=BLUE, alpha=0.55, lw=0)
    axs[2].fill_between(roll.index, roll, 0, where=roll < 0, color=OCHRE, alpha=0.7, lw=0)
    axs[2].set_title("Rolling 36-month information ratio, regime rule vs static core", fontsize=10)
    axs[2].xaxis.set_major_locator(mdates.YearLocator(3))
    axs[2].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    for a in axs:
        a.grid(axis="x", visible=False)
    f.tight_layout(h_pad=0.5)
    save(f, "f4_cumulative.png")


# ---------------------------------------------------------------- F5 stress episodes
def f5():
    ep = res["episodes"]
    keys = ["treasury", "static", "regime", "credit_heavy"]
    f, ax = fig(1100, 820)
    n = len(ep)
    y = np.arange(n)[::-1]
    h = 0.2
    for j, k in enumerate(keys):
        v = np.array([e[k] for e in ep]) * 100
        ax.barh(y + (1.5 - j) * h, v, h * 0.86, color=COL[k], label=NAME[k], zorder=3)
    ax.axvline(0, color=INK, lw=0.8)
    lab = [f"{e['episode']}\n{pd.Timestamp(e['start']).strftime('%b %y')}–{pd.Timestamp(e['end']).strftime('%b %y')} · {e['type']}"
           for e in ep]
    ax.set_yticks(y, lab, fontsize=8.8)
    ax.xaxis.set_major_formatter(pct)
    ax.set_xlabel("Cumulative return over the episode, net of costs")
    ax.legend(loc="lower center", bbox_to_anchor=(0.4, 1.0), ncol=2, fontsize=8.5)
    ax.grid(axis="y", visible=False)
    f.tight_layout()
    save(f, "f5_stress_episodes.png")


# ---------------------------------------------------------------- F6 allocation through time
def f6():
    w = ps[[c for c in ps.columns if c.startswith("w_regime_")]].copy()
    w.columns = [c.replace("w_regime_", "") for c in w.columns]
    grp = pd.DataFrame({"Cash & UST 2Y": w["tbill"] + w["ust_2y"], "UST 5Y & 10Y": w["ust_5y"] + w["ust_10y"],
                        "IG credit": w["ig_credit"], "HY credit": w["hy_credit"]}) * 100
    f, ax = fig(1100, 600)
    cols = ["#C9CED6", GREY, NAVY, BLUE]
    ax.stackplot(grp.index, grp.T.values, labels=grp.columns, colors=cols, step="post", lw=0)
    ax.set_ylim(0, 100)
    ax.yaxis.set_major_formatter(pct)
    ax.set_ylabel("Portfolio weight")
    ax2 = ax.twinx()
    ax2.plot(ps.index, ps["rate_dur_regime"], color=OCHRE, lw=1.6, label="Rate duration (yrs, right)")
    ax2.set_ylim(0, 6)
    ax2.set_ylabel("Empirical rate duration (years)", color=OCHRE)
    ax2.tick_params(axis="y", colors=OCHRE)
    ax2.grid(False)
    ax2.spines["right"].set_visible(True)
    ax2.spines["right"].set_color(GRID)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1[::-1] + h2, l1[::-1] + l2, loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3, fontsize=8.5,
              columnspacing=1.2)
    ax.xaxis.set_major_locator(mdates.YearLocator(3))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.grid(axis="x", visible=False)
    ax.set_xlim(ps.index[0], ps.index[-1])
    f.tight_layout()
    save(f, "f6_allocation.png")


# ---------------------------------------------------------------- F7 return decomposition
def f7():
    keys = ["treasury", "static", "regime", "credit_heavy"]
    comp = [("cash", "T-bill carry", "#C9CED6"), ("duration", "Duration (Treasury exposure)", GREY),
            ("credit", "Credit (duration-hedged)", BLUE), ("costs", "Trading costs", "#A8473A")]
    f, ax = fig(820, 600)
    y = np.arange(len(keys))[::-1]
    for i, k in enumerate(keys):
        d = res["exposures"][k]["decomp_ann"]
        left_pos, left_neg = 0.0, 0.0
        for c, lab, col in comp:
            v = d[c] * 100
            if v >= 0:
                ax.barh(y[i], v, 0.55, left=left_pos, color=col, label=lab if i == 0 else None, zorder=3)
                left_pos += v
            else:
                ax.barh(y[i], v, 0.55, left=left_neg, color=col, label=lab if i == 0 else None, zorder=3)
                left_neg += v
        ax.text(left_pos + 0.08, y[i], f"{sum(d.values()) * 100:.1f}%", va="center", fontsize=9, color=INK)
    ax.set_yticks(y, ["Treasury only", "Static core", "Regime rule", "Credit heavy"], fontsize=9.5)
    ax.axvline(0, color=INK, lw=0.8)
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.set_xlabel("Average annual contribution, 2003–2024")
    ax.legend(loc="upper center", bbox_to_anchor=(0.4, -0.2), ncol=2, fontsize=8.5)
    ax.grid(axis="y", visible=False)
    ax.set_xlim(-0.4, 7.4)
    f.tight_layout()
    save(f, "f7_decomposition.png")


# ---------------------------------------------------------------- F8 robustness: eras forest + grid + costs
def f8():
    sd = res["sharpe_diff_vs_static"]
    lh = res["long_history"]
    ph = res["post_hoc_value_tilt"]
    rows = [("Regime rule · 2003–24 (primary)", sd["regime"], BLUE),
            ("Regime rule · 1963–2002 (out of sample)", lh["oos_1963_2002"]["sharpe_diff_regime_vs_static"], BLUE),
            ("Regime rule · 1929–62 (holdout)", ph["holdout_1929_1962"]["regime_vs_static"], BLUE),
            ("Vol-managed credit · 2003–24", sd["volman"], SLATE),
            ("Value tilt (post-hoc) · 2003–24", ph["sharpe_diff_vs_static_trace"], COL["value"]),
            ("Value tilt (post-hoc) · 1963–2002", ph["sharpe_diff_vs_static_1963_2002"], COL["value"]),
            ("Value tilt (post-hoc) · 1929–62 (holdout)", ph["holdout_1929_1962"]["value_vs_static"], COL["value"])]
    f, ax = fig(1240, 640)
    ax.set_axisbelow(True)
    y = np.arange(len(rows))[::-1]
    for i, (lab, d, c) in enumerate(rows):
        ax.plot([d["lo"], d["hi"]], [y[i], y[i]], color=c, lw=2.6, solid_capstyle="butt", zorder=3)
        ax.plot(d["diff"], y[i], "o", color=c, ms=8, mec=BG, mew=1.2, zorder=4)
        ax.text(1.03, y[i], f"{d['diff']:+.2f}   [{d['lo']:+.2f}, {d['hi']:+.2f}]", va="center", fontsize=9.5,
                color=INK, transform=matplotlib.transforms.blended_transform_factory(ax.transAxes, ax.transData))
    ax.axvline(0, color=INK, lw=0.8)
    ax.set_yticks(y, [r[0] for r in rows], fontsize=9.2)
    ax.set_xlim(-0.45, 0.45)
    ax.set_xticks([-0.4, -0.2, 0, 0.2, 0.4])
    ax.text(1.03, len(rows) - 0.4, "Δ Sharpe   [95% CI]", fontsize=9.5, fontweight="bold", color=INK,
            transform=matplotlib.transforms.blended_transform_factory(ax.transAxes, ax.transData))
    ax.set_xlabel("Sharpe ratio minus static benchmark (95% CI, paired stationary block bootstrap)")
    ax.grid(axis="y", visible=False)
    f.tight_layout()
    save(f, "f8_eras_forest.png")

    g = pd.DataFrame(res["param_grid"])
    g5 = g[g.pct == 0.5].pivot(index="window", columns="chg", values="sharpe_minus_static")
    f, ax = fig(560, 430)
    im = ax.imshow(g5.values, cmap="RdBu", vmin=-0.2, vmax=0.2, aspect="auto")
    for i in range(g5.shape[0]):
        for j in range(g5.shape[1]):
            v = g5.values[i, j]
            ax.text(j, i, f"{v:+.2f}", ha="center", va="center", fontsize=10, color=INK)
    ax.set_xticks(range(3), [f"{c} mo" for c in g5.columns])
    ax.set_yticks(range(3), [f"{w // 12} yr" for w in g5.index])
    ax.set_xlabel("Spread-change look-back (widening test)")
    ax.set_ylabel("Look-back for ‘wide’")
    ax.grid(False)
    ax.add_patch(plt.Rectangle((0.5, 0.5), 1, 1, fill=False, ec=INK, lw=1.6))
    f.tight_layout()
    save(f, "f9_param_grid.png")

    cs = res["cost_sensitivity"]
    m = [float(k) for k in cs]
    f, ax = fig(760, 470)
    ax.plot(m, [cs[k]["static_sharpe"] for k in cs], "o-", color=NAVY, label="Static core")
    ax.plot(m, [cs[k]["regime_sharpe"] for k in cs], "o-", color=BLUE, label="Regime rule")
    ax.plot(m, [cs[k]["volman_sharpe"] for k in cs], "o--", color=SLATE, label="Vol-managed")
    ax.set_xticks(m, ["0×", "1×", "2×", "4×"])
    ax.set_xlabel("Transaction cost multiple (1× = base case)")
    ax.set_ylabel("Sharpe ratio, 2003–24")
    ax.legend(fontsize=8.5, loc="upper center", bbox_to_anchor=(0.5, -0.32), ncol=3, columnspacing=0.8, handlelength=1.4)
    ax.grid(axis="x", visible=False)
    f.tight_layout()
    save(f, "f10_costs.png")


for fn in (f1, f2, f3, f4, f5, f6, f7, f8):
    fn()
print(sorted(p.name for p in FIG.iterdir()))
