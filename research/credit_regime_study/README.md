# Credit regime study (December 2026)

Dynamic credit allocation across market regimes, built on the LIFECYCLE platform for a credit-investing discussion.

- `analysis.py`: all computations. It reads `data/processed/panel.parquet` and writes `output/results.json`
  (aggregates only), portfolio-level series and public signals.
- `charts.py`: deck figures in `figures/`.
- `INTERVIEW_PREP.md`: talk track, Q&A and questions to ask.

Reproduce (needs the WRDS-built panel in `data/processed/`):

```bash
backend/.venv/bin/python research/credit_regime_study/analysis.py
backend/.venv/bin/python research/credit_regime_study/charts.py
```

Design summary: public, point-in-time signals (Moody’s Baa − 10Y CMT spread, VIX, curve); the regime observed at
month-end t sets weights for t+1. Regime weights were fixed before testing. The primary sample is 2003–2024 (WRDS
Bond Returns IG/HY indexes, CRSP Treasuries/T-bills). The out-of-sample eras are 1963–2002 (Baa vs 10Y, model-generated
par-bond returns) and 1929–62 (Baa vs Aaa, opened once after the rules were frozen). The value tilt is post-hoc and
labelled as such. Inference uses paired stationary block-bootstrap CIs (`lifecycle.engine.scenarios.bootstrap`).

`output/results.json` holds aggregate statistics only. The `output/*.parquet` series (portfolio-level and public, derived
from licensed WRDS data) are gitignored and regenerate with `analysis.py`.
numpy may print spurious `RuntimeWarning: ... encountered in matmul` messages from the macOS Accelerate BLAS; the
results are finite and unaffected.

## Four-page note

`brief/credit_regimes.tex` → `brief/credit_regimes.pdf`. Its figures (`brief/figures/`, views FI-09, MS-06, SC-08 and SC-14)
are screenshots of the running LIFECYCLE app (`make dev`), taken in light theme; its tables come from `output/results.json`.
Build it with:

```bash
cd research/credit_regime_study/brief && tectonic -X compile credit_regimes.tex
```
