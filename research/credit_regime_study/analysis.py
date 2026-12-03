"""Dynamic credit allocation across market regimes: a credit-investing study built on the LIFECYCLE platform.

Reuses the platform's canonical monthly panel (data/processed/panel.parquet), its par-bond repricing model
(lifecycle.data.public_models), stationary block bootstrap (lifecycle.engine.scenarios.bootstrap) and
fixed-income analytics (lifecycle.engine.fixed_income).

Design rules (fixed before any strategy result was computed):
* Signals are public FRED series (Moody's Baa yield, 10Y CMT, VIX) that are published by the start of the
  next month. The regime observed at the end of month t sets the weights that earn month t+1's returns.
* "Wide" = spread above its trailing 120-month median (PIT). "Widening" = spread up over the past 6 months.
* Regime weights are set from the credit-cycle prior (add credit when spreads are wide and tightening,
  cut credit when spreads widen). They are not fitted to returns. The sensitivity grid reports every variant.
* Primary sample: Jan 2003 - Dec 2024 (TRACE-era WRDS Bond Returns IG/HY indexes, CRSP Treasuries/T-bills).
  Out-of-sample in time: Jul 1963 - Dec 2002 using model-generated public proxies (Baa and 10Y CMT yields
  repriced as 10-year par bonds), which never touch the primary sample.
* Governance: WRDS-derived series leave this script only as aggregates or portfolio-level results.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from lifecycle.data.public_models import par_bond_returns  # noqa: E402
from lifecycle.engine import fixed_income  # noqa: E402
from lifecycle.engine.scenarios.bootstrap import StationaryBootstrap, politis_white_block_length  # noqa: E402

OUT = Path(__file__).resolve().parent / "output"
OUT.mkdir(exist_ok=True)
RNG_SEED = 20261202

# ------------------------------------------------------------------------------------------------ data
panel = pd.read_parquet(ROOT / "data/processed/panel.parquet")
W = panel.pivot_table(index="month_end", columns="series_id", values="value").sort_index()
W.index = pd.DatetimeIndex(W.index)
catalog = pd.read_parquet(ROOT / "data/processed/series_catalog.parquet")
CATALOG_HASH = json.loads((ROOT / "data/processed/panel_meta.json").read_text())["catalog_hash"]

ASSETS = ["tbill", "ust_2y", "ust_5y", "ust_10y", "ig_credit", "hy_credit"]
LABEL = {"tbill": "T-bills", "ust_2y": "UST 2Y", "ust_5y": "UST 5Y", "ust_10y": "UST 10Y",
         "ig_credit": "IG credit", "hy_credit": "HY credit"}
START, END = "2003-01-31", "2024-12-31"

# ------------------------------------------------------------------------------------------------ signals
spread = (W["y_baa"] - W["y_dgs10"]).dropna()          # Moody's Baa - 10Y CMT, decimal (monthly average)
vix = W["s_vixcls"].dropna()                           # month-end
slope = (W["y_dgs10"] - W["y_tb3ms"]).dropna()         # 10Y - 3M
REGIMES = ["Recovery", "Expansion", "Late cycle", "Stress"]
REGIME_DESC = {"Recovery": "wide & tightening", "Expansion": "tight & tightening",
               "Late cycle": "tight & widening", "Stress": "wide & widening"}


def regime_series(s: pd.Series, window: int = 120, chg: int = 6, pct: float = 0.5) -> pd.Series:
    """Regime observed at the END of each month (uses data through that month only)."""
    thr = s.rolling(window, min_periods=window).quantile(pct)
    wide = s > thr
    widening = (s - s.shift(chg)) > 0
    lab = pd.Series(np.where(wide & ~widening, "Recovery", np.where(~wide & ~widening, "Expansion",
                    np.where(~wide & widening, "Late cycle", "Stress"))), index=s.index)
    return lab[thr.notna() & s.shift(chg).notna()]


def spread_pctile(s: pd.Series, window: int = 120) -> pd.Series:
    return s.rolling(window, min_periods=window).apply(lambda x: (x[:-1] < x[-1]).mean(), raw=True)


# ------------------------------------------------------------------------------------------------ strategies
STATIC = {"tbill": .10, "ust_2y": .10, "ust_5y": .15, "ust_10y": .15, "ig_credit": .35, "hy_credit": .15}
TREASURY = {"ust_2y": 1 / 3, "ust_5y": 1 / 3, "ust_10y": 1 / 3}
CREDIT_HEAVY = {"ig_credit": .5, "hy_credit": .5}
REGIME_W = {
    "Recovery":   {"tbill": .05, "ust_2y": .05, "ust_5y": .10, "ust_10y": .10, "ig_credit": .35, "hy_credit": .35},
    "Expansion":  dict(STATIC),
    "Late cycle": {"tbill": .10, "ust_2y": .15, "ust_5y": .20, "ust_10y": .20, "ig_credit": .30, "hy_credit": .05},
    "Stress":     {"tbill": .15, "ust_2y": .20, "ust_5y": .25, "ust_10y": .20, "ig_credit": .15, "hy_credit": .05},
}
COST_BPS = {"tbill": 0.0, "ust_2y": 1.0, "ust_5y": 1.5, "ust_10y": 2.0, "ig_credit": 10.0, "hy_credit": 25.0}
NAMES = {"treasury": "Treasury only", "static": "Static core", "credit_heavy": "Credit heavy",
         "regime": "Spread-regime rule", "volman": "Vol-managed credit", "matched": "Static, matched exposure"}


def wvec(d: dict, cols=ASSETS) -> np.ndarray:
    return np.array([d.get(a, 0.0) for a in cols])


def run_strategy(target: pd.DataFrame, R: pd.DataFrame, cost: dict, cost_mult: float = 1.0) -> pd.DataFrame:
    """Monthly rebalance to target at the start of each month; costs on executed notional vs drifted weights."""
    cols = list(R.columns)
    c = np.array([cost[a] for a in cols]) * 1e-4 * cost_mult
    drift = None
    rows = []
    for t in R.index:
        tgt = target.loc[t, cols].to_numpy(float)
        trade = np.abs(tgt - drift) if drift is not None else np.zeros(len(cols))
        tc = float(trade @ c)
        r = R.loc[t].to_numpy(float)
        gross = float(tgt @ r)
        net = (1 - tc) * (1 + gross) - 1
        drift = tgt * (1 + r) / (1 + gross)
        rows.append((t, net, gross, tc, trade.sum() / 2))
    return pd.DataFrame(rows, columns=["month_end", "net", "gross", "cost", "turnover"]).set_index("month_end")


def const_target(d: dict, idx, cols=ASSETS) -> pd.DataFrame:
    return pd.DataFrame(np.tile(wvec(d, cols), (len(idx), 1)), index=idx, columns=cols)


def regime_target(dec_regime: pd.Series, idx, weights=REGIME_W, cols=ASSETS) -> pd.DataFrame:
    return pd.DataFrame([wvec(weights[dec_regime.loc[t]], cols) for t in idx], index=idx, columns=cols)


def volman_target(R: pd.DataFrame, idx, months: int = 6) -> pd.DataFrame:
    """Scale the static credit sleeve by (PIT median trailing vol / current trailing vol), clipped [0.4, 1.5].
    Credit weight removed or added is offset pro rata across the static non-credit sleeves."""
    sleeve = R[["ig_credit", "hy_credit"]] @ np.array([.7, .3])
    tv = sleeve.rolling(months).std() * np.sqrt(12)          # known at end of month t
    target_vol = tv.expanding(min_periods=24).median()
    k = (target_vol / tv).clip(0.4, 1.5).shift(1)           # decide for month t+1
    base = wvec(STATIC)
    credit = np.isin(ASSETS, ["ig_credit", "hy_credit"])
    out = []
    for t in idx:
        kk = k.get(t, np.nan)
        kk = 1.0 if not np.isfinite(kk) else float(kk)
        w = base.copy()
        w[credit] *= kk
        nc = base[~credit]
        w[~credit] = nc / nc.sum() * (1 - w[credit].sum())
        out.append(w)
    return pd.DataFrame(out, index=idx, columns=ASSETS), k


# ------------------------------------------------------------------------------------------------ metrics
def metrics(r: pd.Series, rf: pd.Series, extra: pd.DataFrame | None = None) -> dict:
    r = r.dropna()
    rf = rf.reindex(r.index)
    ex = r - rf
    n = len(r)
    wealth = (1 + r).cumprod()
    dd = wealth / wealth.cummax() - 1
    down = ex[ex < 0]
    dd_dev = np.sqrt((np.minimum(ex, 0) ** 2).mean())
    q = r.quantile(0.05)
    roll12 = (1 + r).rolling(12).apply(np.prod, raw=True) - 1
    out = {"ann_return": float(wealth.iloc[-1] ** (12 / n) - 1), "ann_vol": float(r.std() * np.sqrt(12)),
           "sharpe": float(ex.mean() / ex.std() * np.sqrt(12)),
           "sortino": float(ex.mean() * 12 / (dd_dev * np.sqrt(12))) if dd_dev > 0 else None,
           "max_drawdown": float(dd.min()), "var95_m": float(-q), "es95_m": float(-r[r <= q].mean()),
           "worst_12m": float(roll12.min()), "pct_pos_months": float((r > 0).mean()), "n_months": n,
           "calmar": float((wealth.iloc[-1] ** (12 / n) - 1) / -dd.min()) if dd.min() < 0 else None}
    if extra is not None:
        out["turnover_ann"] = float(extra["turnover"].mean() * 12)
        out["cost_bps_ann"] = float(extra["cost"].mean() * 12 * 1e4)
    _ = down
    return out


def sharpe(x: np.ndarray, rf: np.ndarray) -> np.ndarray:
    ex = x - rf
    return ex.mean(axis=-1) / ex.std(axis=-1, ddof=1) * np.sqrt(12)


def paired_sharpe_ci(a: pd.Series, b: pd.Series, rf: pd.Series, n_boot: int = 5000, seed: int = RNG_SEED) -> dict:
    """Stationary block bootstrap (platform generator, Politis-White block length) of the Sharpe difference."""
    X = np.column_stack([a.to_numpy(), b.to_numpy(), rf.reindex(a.index).to_numpy()])
    bl = politis_white_block_length((a - b).to_numpy())
    gen = StationaryBootstrap(X, np.zeros(len(X)), block_length=max(bl, 3.0))
    sims, _, _ = gen.simulate(n_boot, len(X), np.random.default_rng(seed), None)
    d = sharpe(sims[:, :, 0], sims[:, :, 2]) - sharpe(sims[:, :, 1], sims[:, :, 2])
    obs = float(sharpe(X[:, 0], X[:, 2]) - sharpe(X[:, 1], X[:, 2]))
    return {"diff": obs, "lo": float(np.percentile(d, 2.5)), "hi": float(np.percentile(d, 97.5)),
            "p_le_0": float((d <= 0).mean()), "block_length": float(max(bl, 3.0)), "n_boot": n_boot}


def nw_se(y: np.ndarray, lags: int) -> float:
    y = y - y.mean()
    n = len(y)
    g0 = (y @ y) / n
    s = g0
    for L in range(1, lags + 1):
        s += 2 * (1 - L / (lags + 1)) * (y[L:] @ y[:-L]) / n
    return float(np.sqrt(max(s, 0) / n))


def ols_nw(y: np.ndarray, X: np.ndarray, lags: int) -> tuple[np.ndarray, np.ndarray, float]:
    X1 = np.column_stack([np.ones(len(y)), X])
    b = np.linalg.lstsq(X1, y, rcond=None)[0]
    e = y - X1 @ b
    n, k = X1.shape
    XtXi = np.linalg.inv(X1.T @ X1)
    S = np.zeros((k, k))
    for L in range(lags + 1):
        w = 1.0 if L == 0 else 2 * (1 - L / (lags + 1))
        G = (X1[L:] * e[L:, None]).T @ (X1[:len(y) - L] * e[:len(y) - L, None])
        S += w * (G + G.T) / 2 if L > 0 else G
    V = XtXi @ S @ XtXi
    r2 = 1 - (e @ e) / (((y - y.mean()) ** 2).sum())
    return b, np.sqrt(np.diag(V)), float(r2)


def oos_r2(y: pd.Series, x: pd.DataFrame, min_train: int = 120, horizon: int = 12) -> float:
    """Campbell-Thompson OOS R^2 vs the expanding historical mean; the model at t uses only targets
    already realised at t (y up to t - horizon)."""
    y = y.dropna()
    x = x.reindex(y.index).dropna()
    y = y.reindex(x.index)
    num = den = 0.0
    idx = y.index
    for i in range(min_train + horizon, len(idx)):
        tr = slice(0, i - horizon + 1)
        yt, xt = y.iloc[tr].to_numpy(), x.iloc[tr].to_numpy()
        X1 = np.column_stack([np.ones(len(yt)), xt])
        b = np.linalg.lstsq(X1, yt, rcond=None)[0]
        pred = float(np.r_[1, x.iloc[i].to_numpy()] @ b)
        num += (y.iloc[i] - pred) ** 2
        den += (y.iloc[i] - yt.mean()) ** 2
    return float(1 - num / den)


# ================================================================================================ PRIMARY
R = W.loc[START:END, ASSETS].dropna()
rf = R["tbill"]
idx = R.index
assert len(idx) == 264, len(idx)

reg_obs = regime_series(spread)                         # observed at end of month t
dec_reg = reg_obs.shift(1).reindex(W.index)             # decision regime for month t
dec_reg = dec_reg.reindex(idx)
assert dec_reg.notna().all()

targets = {
    "treasury": const_target(TREASURY, idx), "static": const_target(STATIC, idx),
    "credit_heavy": const_target(CREDIT_HEAVY, idx), "regime": regime_target(dec_reg, idx),
}
targets["volman"], vol_k = volman_target(W[["ig_credit", "hy_credit"]].dropna(), idx)
avg_w = targets["regime"].mean()
targets["matched"] = const_target(avg_w.to_dict(), idx)
runs = {k: run_strategy(v, R, COST_BPS) for k, v in targets.items()}
nets = pd.DataFrame({k: v["net"] for k, v in runs.items()})

results: dict = {"meta": {"catalog_hash": CATALOG_HASH, "sample": [START, END], "n_months": len(idx),
                          "signals": "Baa-10Y spread (FRED BAA, GS10 monthly avg), VIX month-end; published by "
                                     "start of the following month; regime at end-t sets weights for t+1",
                          "costs_bps_one_way": COST_BPS, "static_weights": STATIC, "regime_weights": REGIME_W,
                          "seed": RNG_SEED}}
results["metrics"] = {k: metrics(nets[k], rf, runs[k]) for k in nets}
results["metrics_gross"] = {k: metrics(runs[k]["gross"], rf) for k in nets}
results["avg_weights_regime"] = avg_w.to_dict()
results["regime_counts"] = dec_reg.value_counts().to_dict()
results["sharpe_diff_vs_static"] = {k: paired_sharpe_ci(nets[k], nets["static"], rf) for k in
                                    ["regime", "volman", "matched", "credit_heavy", "treasury"]}
results["sharpe_diff_regime_vs_matched"] = paired_sharpe_ci(nets["regime"], nets["matched"], rf)
results["sharpe_diff_volman_vs_static"] = results["sharpe_diff_vs_static"]["volman"]

# ---- subperiods
subs = {"2003-2013": ("2003-01-31", "2013-12-31"), "2014-2024": ("2014-01-31", "2024-12-31"),
        "ex-GFC (2010-2024)": ("2010-01-31", "2024-12-31")}
results["subperiods"] = {}
for name, (a, b) in subs.items():
    results["subperiods"][name] = {k: {kk: metrics(nets[k].loc[a:b], rf.loc[a:b], runs[k].loc[a:b])[kk]
                                       for kk in ("ann_return", "ann_vol", "sharpe", "max_drawdown")}
                                   for k in ["treasury", "static", "credit_heavy", "regime", "volman"]}

# ---- cost sensitivity
results["cost_sensitivity"] = {}
for m in (0.0, 1.0, 2.0, 4.0):
    rr = run_strategy(targets["regime"], R, COST_BPS, m)["net"]
    vv = run_strategy(targets["volman"], R, COST_BPS, m)["net"]
    ss = run_strategy(targets["static"], R, COST_BPS, m)["net"]
    results["cost_sensitivity"][str(m)] = {"regime_sharpe": metrics(rr, rf)["sharpe"],
                                           "volman_sharpe": metrics(vv, rf)["sharpe"],
                                           "static_sharpe": metrics(ss, rf)["sharpe"],
                                           "regime_ann_return": metrics(rr, rf)["ann_return"],
                                           "static_ann_return": metrics(ss, rf)["ann_return"]}

# ---- parameter sensitivity grid (every variant reported)
grid = []
for window in (60, 120, 180):
    for chg in (3, 6, 12):
        for pct in (0.5, 0.6):
            ro = regime_series(spread, window, chg, pct).shift(1).reindex(idx)
            if ro.isna().any():
                continue
            net = run_strategy(regime_target(ro, idx), R, COST_BPS)["net"]
            m = metrics(net, rf)
            grid.append({"window": window, "chg": chg, "pct": pct, "sharpe": m["sharpe"],
                         "max_dd": m["max_drawdown"], "ann_return": m["ann_return"],
                         "sharpe_minus_static": m["sharpe"] - results["metrics"]["static"]["sharpe"]})
results["param_grid"] = grid

# ---- regime-conditional asset returns (decision regime -> next-month return)
beta = {}
for a in ["ig_credit", "hy_credit", "ust_2y", "ust_5y"]:
    y = (R[a] - rf).to_numpy()
    x = (R["ust_10y"] - rf).to_numpy()
    beta[a] = float(np.cov(y, x)[0, 1] / np.var(x, ddof=1))
results["rate_beta_to_ust10"] = beta
hedged = {a: R[a] - rf - beta[a] * (R["ust_10y"] - rf) for a in ["ig_credit", "hy_credit"]}
cond = {}
for g in REGIMES:
    m = dec_reg == g
    row = {"n": int(m.sum())}
    for a in ASSETS[1:]:
        e = (R[a] - rf)[m]
        row[a + "_excess"] = float(e.mean() * 12)
        row[a + "_excess_se"] = float(nw_se(e.to_numpy(), 3) * 12)
    for a in ["ig_credit", "hy_credit"]:
        e = hedged[a][m]
        row[a + "_hedged"] = float(e.mean() * 12)
        row[a + "_hedged_se"] = float(nw_se(e.to_numpy(), 3) * 12)
        row[a + "_vol"] = float((R[a] - rf)[m].std() * np.sqrt(12))
    for k in ["static", "regime", "treasury", "credit_heavy"]:
        row[k + "_ann"] = float(nets[k][m].mean() * 12)
    cond[g] = row
results["regime_conditional"] = cond

# ---- forward 12m excess returns by PIT spread percentile (TRACE window)
pct_s = spread_pctile(spread)
fwd = {}
for a in ["ig_credit", "hy_credit"]:
    h = hedged[a]
    f12 = (h[::-1].rolling(12).sum()[::-1]).shift(-1)       # months t+1..t+12 after a signal at end of t
    fwd[a] = f12
df_f = pd.DataFrame({"pct": pct_s.reindex(idx), "ig": fwd["ig_credit"], "hy": fwd["hy_credit"]}).dropna()
bins = pd.cut(df_f["pct"], [-0.01, 1 / 3, 2 / 3, 1.01], labels=["Tight (bottom third)", "Middle", "Wide (top third)"])
results["forward_by_spread_tercile_trace"] = {
    str(k): {"n": int(len(g)), "ig_fwd12": float(g["ig"].mean()), "hy_fwd12": float(g["hy"].mean()),
             "hy_p_neg": float((g["hy"] < 0).mean()), "ig_p_neg": float((g["ig"] < 0).mean())}
    for k, g in df_f.groupby(bins, observed=True)}

# ---- predictive regressions (TRACE window): fwd 12m hedged HY / IG excess on PIT signals
sig = pd.DataFrame({"spread": spread, "d6_spread": spread - spread.shift(6), "vix": vix, "slope": slope})
pred = {}
for a in ["hy_credit", "ig_credit"]:
    d = pd.concat([fwd[a].rename("y"), sig.reindex(idx)], axis=1).dropna()
    pred[a] = {}
    for x in ["spread", "d6_spread", "vix", "slope"]:
        b, se, r2 = ols_nw(d["y"].to_numpy(), d[[x]].to_numpy(), 12)
        sd = d[x].std()
        pred[a][x] = {"coef_per_1sd": float(b[1] * sd), "t_nw": float(b[1] / se[1]), "r2": r2, "n": len(d)}
results["predictive_trace"] = pred

# ================================================================================================ LONG HISTORY
# Model-generated public proxies, 10-year par bonds repriced monthly from Moody's Baa and 10Y CMT yields.
corp = par_bond_returns(W["y_baa"].loc["1953-04-30":].dropna(), 10.0)
ust_m = par_bond_returns(W["y_dgs10"].dropna(), 10.0)
LH = pd.concat([W["tbill"], ust_m.rename("ust_10y"), corp.rename("corp")], axis=1).dropna()
LH_ASSETS = ["tbill", "ust_10y", "corp"]
LH_COST = {"tbill": 0.0, "ust_10y": 2.0, "corp": 15.0}
lh_reg = regime_series(spread).shift(1).reindex(LH.index)


def lh_w(credit: float) -> dict:
    return {"tbill": (1 - credit) * 0.2, "ust_10y": (1 - credit) * 0.8, "corp": credit}


LH_CREDIT = {"Recovery": .70, "Expansion": .50, "Late cycle": .35, "Stress": .20}


def lh_backtest(a: str, b: str) -> dict:
    Rl = LH.loc[a:b, LH_ASSETS]
    ix = Rl.index
    dr = lh_reg.reindex(ix)
    ok = dr.notna()
    Rl, ix, dr = Rl[ok], ix[ok], dr[ok]
    tg = {"treasury": const_target({"ust_10y": 1.0}, ix, LH_ASSETS), "static": const_target(lh_w(.5), ix, LH_ASSETS),
          "credit_heavy": const_target({"corp": 1.0}, ix, LH_ASSETS),
          "regime": pd.DataFrame([wvec(lh_w(LH_CREDIT[dr.loc[t]]), LH_ASSETS) for t in ix], index=ix, columns=LH_ASSETS)}
    rn = {k: run_strategy(v, Rl, LH_COST) for k, v in tg.items()}
    nt = pd.DataFrame({k: v["net"] for k, v in rn.items()})
    rfl = Rl["tbill"]
    return {"window": [ix[0].date().isoformat(), ix[-1].date().isoformat()], "n": len(ix),
            "metrics": {k: metrics(nt[k], rfl, rn[k]) for k in nt},
            "sharpe_diff_regime_vs_static": paired_sharpe_ci(nt["regime"], nt["static"], rfl),
            "regime_counts": dr.value_counts().to_dict()}, nt


results["long_history"] = {}
lh_oos, lh_oos_nets = lh_backtest("1963-07-31", "2002-12-31")
results["long_history"]["oos_1963_2002"] = lh_oos
lh_same, _ = lh_backtest(START, END)
results["long_history"]["proxy_2003_2024"] = lh_same
# proxy validation: correlation of proxy credit excess with TRACE IG hedged excess
px = (LH["corp"] - LH["ust_10y"]).reindex(idx)
results["proxy_validation"] = {"corr_proxy_vs_trace_ig_hedged": float(np.corrcoef(px, hedged["ig_credit"])[0, 1]),
                               "corr_proxy_vs_trace_hy_hedged": float(np.corrcoef(px, hedged["hy_credit"])[0, 1])}

# long-history conditional and forward returns (proxy credit excess over Treasury)
cx = (LH["corp"] - LH["ust_10y"])
lhc = {}
for g in REGIMES:
    m = (lh_reg == g) & (lh_reg.index <= "2002-12-31")
    e = cx[m.reindex(cx.index).fillna(False)]
    lhc[g] = {"n": int(len(e)), "credit_excess": float(e.mean() * 12), "se": float(nw_se(e.to_numpy(), 3) * 12)}
results["long_history"]["regime_conditional_proxy_1963_2002"] = lhc
f12p = (cx[::-1].rolling(12).sum()[::-1]).shift(-1)
dfp = pd.DataFrame({"pct": spread_pctile(spread).reindex(cx.index), "y": f12p}).dropna()
dfp = dfp.loc[:"2002-12-31"]
bp = pd.cut(dfp["pct"], [-0.01, 1 / 3, 2 / 3, 1.01], labels=["Tight (bottom third)", "Middle", "Wide (top third)"])
results["long_history"]["forward_by_tercile_proxy_1963_2002"] = {
    str(k): {"n": int(len(g)), "fwd12": float(g["y"].mean()), "p_neg": float((g["y"] < 0).mean())}
    for k, g in dfp.groupby(bp, observed=True)}
# predictive regression + OOS R^2 on the long proxy history (1963-2024)
dlh = pd.concat([f12p.rename("y"), sig[["spread", "d6_spread", "slope"]]], axis=1).loc["1963-07-31":"2023-12-31"].dropna()
pl = {}
for x in ["spread", "d6_spread", "slope"]:
    b, se, r2 = ols_nw(dlh["y"].to_numpy(), dlh[[x]].to_numpy(), 12)
    pl[x] = {"coef_per_1sd": float(b[1] * dlh[x].std()), "t_nw": float(b[1] / se[1]), "r2": r2, "n": len(dlh),
             "oos_r2": oos_r2(dlh["y"], dlh[[x]])}
results["long_history"]["predictive_proxy_1963_2023"] = pl

# ================================================================================================ STRESS
EPISODES = [
    ("GFC", "2007-07-31", "2009-03-31", "Recession + liquidity"),
    ("Euro crisis / US downgrade", "2011-05-31", "2011-09-30", "Credit / sovereign"),
    ("Taper tantrum", "2013-05-31", "2013-08-31", "Rates"),
    ("Energy / HY sell-off", "2015-06-30", "2016-02-29", "Credit-specific"),
    ("Q4 2018", "2018-10-31", "2018-12-31", "Growth scare"),
    ("COVID shock", "2020-02-29", "2020-03-31", "Liquidity"),
    ("2022 inflation shock", "2022-01-31", "2022-10-31", "Inflation / rates"),
]
ep = []
for name, a, b, kind in EPISODES:
    row = {"episode": name, "start": a, "end": b, "type": kind}
    for k in ["treasury", "static", "credit_heavy", "regime", "volman"]:
        row[k] = float((1 + nets[k].loc[a:b]).prod() - 1)
    row["regime_at_start"] = str(dec_reg.loc[a])
    row["regimes_in_window"] = dec_reg.loc[a:b].value_counts().to_dict()
    ep.append(row)
results["episodes"] = ep

LH_EPISODES = [("1973-74 oil / inflation", "1973-01-31", "1974-12-31", "Inflation + recession"),
               ("1979-81 Volcker", "1979-10-31", "1981-09-30", "Inflation / rates"),
               ("1990 recession", "1990-07-31", "1991-03-31", "Recession"),
               ("1998 LTCM", "1998-08-31", "1998-10-31", "Liquidity"),
               ("2001-02 recession / defaults", "2001-03-31", "2002-10-31", "Recession / default")]
lep = []
for name, a, b, kind in LH_EPISODES:
    row = {"episode": name, "start": a, "end": b, "type": kind,
           "proxy_credit_excess": float(cx.loc[a:b].sum()),
           "ust10_return": float((1 + LH["ust_10y"].loc[a:b]).prod() - 1)}
    for k in lh_oos_nets:
        row[k] = float((1 + lh_oos_nets[k].loc[a:b]).prod() - 1)
    lep.append(row)
results["long_history"]["episodes"] = lep

# ---- Monte Carlo: platform stationary block bootstrap of joint monthly strategy returns
S_KEYS = ["treasury", "static", "credit_heavy", "regime", "volman"]
X = nets[S_KEYS].to_numpy()
lab = dec_reg.map({g: i for i, g in enumerate(REGIMES)}).to_numpy().astype(np.int64)
mc = {}
for cond_name, start_reg in [("unconditional", None), ("start_in_stress", REGIMES.index("Stress")),
                             ("start_in_late_cycle", REGIMES.index("Late cycle"))]:
    gen = StationaryBootstrap(X, np.zeros(len(X)), labels=lab, n_regimes=4)
    sims, _, _ = gen.simulate(20000, 12, np.random.default_rng(RNG_SEED + 1), start_reg)
    r12 = np.prod(1 + sims, axis=1) - 1
    wealth = np.cumprod(1 + sims, axis=1)
    mdd = (wealth / np.maximum.accumulate(np.concatenate([np.ones((len(sims), 1, X.shape[1])), wealth], axis=1)[:, 1:], axis=1) - 1).min(axis=1)
    out = {}
    for j, k in enumerate(S_KEYS):
        q = np.percentile(r12[:, j], 5)
        out[k] = {"median_12m": float(np.median(r12[:, j])), "var95_12m": float(-q),
                  "es95_12m": float(-r12[r12[:, j] <= q, j].mean()), "p_loss_gt_5": float((r12[:, j] < -0.05).mean()),
                  "median_mdd": float(np.median(mdd[:, j])), "p5_mdd": float(np.percentile(mdd[:, j], 5))}
    mc[cond_name] = out
mc["block_length"] = float(gen.block_length)
mc["n_paths"] = 20000
results["monte_carlo_12m"] = mc

# ================================================================================================ EXPOSURES
# rate duration of each sleeve: Treasuries by par-bond modified duration at month-start yields (GSW-derived par
# from CMT approximation: use CMT yields); credit by empirical rate beta x 10Y duration.
y2, y5, y10 = W["y_dgs2"], W["y_dgs5"], W["y_dgs10"]
dur = pd.DataFrame(index=idx)
dur["ust_2y"] = [fixed_income.modified_duration(y2.shift(1).loc[t], y2.shift(1).loc[t], 2.0) for t in idx]
dur["ust_5y"] = [fixed_income.modified_duration(y5.shift(1).loc[t], y5.shift(1).loc[t], 5.0) for t in idx]
dur["ust_10y"] = [fixed_income.modified_duration(y10.shift(1).loc[t], y10.shift(1).loc[t], 10.0) for t in idx]
dur["tbill"] = 1 / 12
dur["ig_credit"] = beta["ig_credit"] * dur["ust_10y"]
dur["hy_credit"] = beta["hy_credit"] * dur["ust_10y"]
# empirical spread beta: hedged excess on change in Baa-10Y spread (monthly averages; attenuated)
ds = (spread - spread.shift(1)).reindex(idx)
sbeta = {}
for a in ["ig_credit", "hy_credit"]:
    b, se, r2 = ols_nw(hedged[a].to_numpy(), ds.to_numpy()[:, None], 3)
    sbeta[a] = {"spread_beta": float(-b[1]), "t": float(-b[1] / se[1]), "r2": r2}
results["spread_beta"] = sbeta
results["model_duration_end2024"] = {a: float(dur[a].iloc[-1]) for a in ASSETS}
expo = {}
for k in ["treasury", "static", "credit_heavy", "regime", "volman"]:
    tg = targets[k]
    rate_d = (tg * dur).sum(axis=1)
    sp_d = tg["ig_credit"] * sbeta["ig_credit"]["spread_beta"] + tg["hy_credit"] * sbeta["hy_credit"]["spread_beta"]
    expo[k] = {"avg_rate_duration": float(rate_d.mean()), "avg_spread_beta": float(sp_d.mean()),
               "avg_credit_weight": float((tg["ig_credit"] + tg["hy_credit"]).mean()),
               "min_credit_weight": float((tg["ig_credit"] + tg["hy_credit"]).min()),
               "max_credit_weight": float((tg["ig_credit"] + tg["hy_credit"]).max()),
               "pnl_rates_up_100bp": float(-(tg.iloc[-1] * dur.iloc[-1]).sum() * 0.01),
               "pnl_spread_up_100bp": float(-(tg.iloc[-1]["ig_credit"] * sbeta["ig_credit"]["spread_beta"] +
                                              tg.iloc[-1]["hy_credit"] * sbeta["hy_credit"]["spread_beta"]) * 0.01)}
    # return decomposition: cash + duration (Treasury excess incl. credit's rate beta) + credit (hedged excess) - costs
    rfx = rf
    dur_c = sum(tg[a] * (R[a] - rf) for a in ["ust_2y", "ust_5y", "ust_10y"]) + \
        sum(tg[a] * beta[a] * (R["ust_10y"] - rf) for a in ["ig_credit", "hy_credit"])
    cr_c = sum(tg[a] * hedged[a] for a in ["ig_credit", "hy_credit"])
    expo[k]["decomp_ann"] = {"cash": float(rfx.mean() * 12), "duration": float(dur_c.mean() * 12),
                             "credit": float(cr_c.mean() * 12), "costs": float(-runs[k]["cost"].mean() * 12)}
results["exposures"] = expo

# timing decomposition of the regime rule vs its matched static: covariance of credit weight and credit returns
cw = targets["regime"][["ig_credit", "hy_credit"]]
results["timing"] = {"regime_credit_weight_by_regime": {g: float(wvec(REGIME_W[g])[4:].sum()) for g in REGIMES}}

# ---------------------------------------------------------------------------------------------- persist
(OUT / "results.json").write_text(json.dumps(results, indent=2, default=float))
# derived portfolio-level series for charts (portfolio aggregates only; stays local, data-licence safe)
series = pd.DataFrame({**{"net_" + k: nets[k] for k in nets}, "dec_regime": dec_reg,
                       "rate_dur_regime": (targets["regime"] * dur).sum(axis=1),
                       "rate_dur_static": (targets["static"] * dur).sum(axis=1),
                       "volman_k": vol_k.reindex(idx)})
for a in ASSETS:
    series["w_regime_" + a] = targets["regime"][a]
    series["w_volman_" + a] = targets["volman"][a]
series.to_parquet(OUT / "portfolio_series.parquet")
pd.DataFrame({"spread": spread, "vix": vix, "slope": slope, "y10": W["y_dgs10"], "usrec": W["s_usrec"],
              "regime_obs": regime_series(spread), "pctile": spread_pctile(spread)}).to_parquet(OUT / "public_signals.parquet")
lh_oos_nets.to_parquet(OUT / "long_history_nets.parquet")
print(json.dumps({k: {kk: round(vv, 4) if isinstance(vv, float) else vv for kk, vv in v.items()}
                  for k, v in results["metrics"].items()}, indent=1))

# ================================================================================================ POST-HOC
# Added AFTER the pre-specified results above were seen (diagnosis: spread level predicts, spread momentum
# does not). Rule fixed before its own results were computed: credit weight 35% / 50% / 65% when the PIT
# Baa-10Y spread percentile (trailing 120m) is in the bottom / middle / top third; IG:HY 70:30 inside credit;
# non-credit sleeves pro rata to the static mix. Untouched holdout: 1929-1962, Baa vs Aaa (quality spread).
VALUE_CREDIT = [0.35, 0.50, 0.65]


def value_weights(c: float) -> dict:
    nc = {"tbill": .2, "ust_2y": .2, "ust_5y": .3, "ust_10y": .3}
    d = {a: v * (1 - c) for a, v in nc.items()}
    d.update({"ig_credit": .7 * c, "hy_credit": .3 * c})
    return d


def tercile(p: float) -> int:
    return 0 if p <= 1 / 3 else (1 if p <= 2 / 3 else 2)


pct_dec = spread_pctile(spread).shift(1)
vt = pd.DataFrame([wvec(value_weights(VALUE_CREDIT[tercile(pct_dec.loc[t])])) for t in idx], index=idx, columns=ASSETS)
runs["value"] = run_strategy(vt, R, COST_BPS)
nets["value"] = runs["value"]["net"]
targets["value"] = vt
ph = {"label": "POST-HOC (designed after seeing the pre-specified results)",
      "trace_2003_2024": metrics(nets["value"], rf, runs["value"]),
      "sharpe_diff_vs_static_trace": paired_sharpe_ci(nets["value"], nets["static"], rf)}
for name, a, b in [("2003-2013", "2003-01-31", "2013-12-31"), ("2014-2024", "2014-01-31", "2024-12-31")]:
    ph["trace_" + name] = {k: metrics(nets[k].loc[a:b], rf.loc[a:b])["sharpe"] for k in ["static", "value", "regime"]}
# 1963-2002 proxy
Rl = LH.loc["1963-07-31":"2002-12-31", LH_ASSETS]
pl_dec = pct_dec.reindex(Rl.index)
ok = pl_dec.notna()
Rl = Rl[ok]
tg_v = pd.DataFrame([wvec({"tbill": .2 * (1 - c), "ust_10y": .8 * (1 - c), "corp": c}, LH_ASSETS) for c in
                     [VALUE_CREDIT[tercile(pl_dec.loc[t])] for t in Rl.index]], index=Rl.index, columns=LH_ASSETS)
rv = run_strategy(tg_v, Rl, LH_COST)
ph["proxy_1963_2002"] = metrics(rv["net"], Rl["tbill"], rv)
ph["sharpe_diff_vs_static_1963_2002"] = paired_sharpe_ci(rv["net"], lh_oos_nets["static"].reindex(Rl.index), Rl["tbill"])
# untouched holdout 1929-1962: Baa vs Aaa (quality spread), 10Y par repricing of both
qs = (W["y_baa"] - W["y_aaa"]).dropna()
aaa = par_bond_returns(W["y_aaa"].dropna(), 10.0)
baa = par_bond_returns(W["y_baa"].dropna(), 10.0)
HQ = pd.concat([W["tbill"], aaa.rename("aaa"), baa.rename("baa")], axis=1).dropna().loc["1929-01-31":"1962-12-31"]
q_dec = spread_pctile(qs).shift(1).reindex(HQ.index)
q_reg = regime_series(qs).shift(1).reindex(HQ.index)
okq = q_dec.notna() & q_reg.notna()
HQ, q_dec, q_reg = HQ[okq], q_dec[okq], q_reg[okq]
HQ_A = ["tbill", "aaa", "baa"]
HQ_COST = {"tbill": 0.0, "aaa": 10.0, "baa": 15.0}


def hq_w(c: float) -> np.ndarray:
    return wvec({"tbill": .2 * (1 - c), "aaa": .8 * (1 - c), "baa": c}, HQ_A)


hq_t = {"static": pd.DataFrame([hq_w(.5)] * len(HQ), index=HQ.index, columns=HQ_A),
        "value": pd.DataFrame([hq_w(VALUE_CREDIT[tercile(q_dec.loc[t])]) for t in HQ.index], index=HQ.index, columns=HQ_A),
        "regime": pd.DataFrame([hq_w(LH_CREDIT[q_reg.loc[t]]) for t in HQ.index], index=HQ.index, columns=HQ_A),
        "high_grade": pd.DataFrame([hq_w(0.0)] * len(HQ), index=HQ.index, columns=HQ_A)}
hq_r = {k: run_strategy(v, HQ, HQ_COST) for k, v in hq_t.items()}
hq_n = pd.DataFrame({k: v["net"] for k, v in hq_r.items()})
ph["holdout_1929_1962"] = {"window": [HQ.index[0].date().isoformat(), HQ.index[-1].date().isoformat()], "n": len(HQ),
                           "assets": "T-bills, Aaa and Baa yields repriced as 10Y par bonds (model-generated; no default losses)",
                           "metrics": {k: metrics(hq_n[k], HQ["tbill"], hq_r[k]) for k in hq_n},
                           "value_vs_static": paired_sharpe_ci(hq_n["value"], hq_n["static"], HQ["tbill"]),
                           "regime_vs_static": paired_sharpe_ci(hq_n["regime"], hq_n["static"], HQ["tbill"])}
ex30 = slice("1940-01-31", "1962-12-31")
ph["holdout_1940_1962_sensitivity"] = {k: metrics(hq_n[k].loc[ex30], HQ["tbill"].loc[ex30])["sharpe"] for k in hq_n}
results["post_hoc_value_tilt"] = ph

# ---- extra diagnostics
contrib = {}
for g in REGIMES:
    m = dec_reg == g
    contrib[g] = float((nets["regime"][m] - nets["static"][m]).sum() / len(idx) * 12)
results["regime_rule_contribution_by_regime_ann"] = contrib
gfc = slice("2007-06-30", "2009-12-31")
results["gfc_max_drawdown"] = {k: float(((1 + nets[k].loc[gfc]).cumprod() / (1 + nets[k].loc[gfc]).cumprod().cummax() - 1).min())
                               for k in nets}
mcb = {}
for bl in (6.0, 12.0):
    gen = StationaryBootstrap(nets[S_KEYS + ["value"]].to_numpy(), np.zeros(len(idx)), block_length=bl)
    sims, _, _ = gen.simulate(20000, 12, np.random.default_rng(RNG_SEED + 2), None)
    r12 = np.prod(1 + sims, axis=1) - 1
    mcb[str(bl)] = {k: float(-r12[r12[:, j] <= np.percentile(r12[:, j], 5), j].mean()) for j, k in enumerate(S_KEYS + ["value"])}
results["mc_es95_12m_block_sensitivity"] = mcb
results["metrics"]["value"] = ph["trace_2003_2024"]
expo_v = vt
results["exposures"]["value"] = {"avg_credit_weight": float((vt["ig_credit"] + vt["hy_credit"]).mean()),
                                 "avg_rate_duration": float((vt * dur).sum(axis=1).mean())}
ep2 = []
for row in results["episodes"]:
    row["value"] = float((1 + nets["value"].loc[row["start"]:row["end"]]).prod() - 1)
    ep2.append(row)
results["episodes"] = ep2
(OUT / "results.json").write_text(json.dumps(results, indent=2, default=float))
series["net_value"] = nets["value"]
for a in ASSETS:
    series["w_value_" + a] = vt[a]
series["rate_dur_value"] = (vt * dur).sum(axis=1)
series.to_parquet(OUT / "portfolio_series.parquet")
print(json.dumps({k: v for k, v in ph.items() if k != "label"}, indent=1, default=float)[:6000])
print(json.dumps({"contrib": contrib, "gfc_dd": results["gfc_max_drawdown"], "mcb": mcb}, indent=1))
