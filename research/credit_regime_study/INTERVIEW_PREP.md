# Interview prep: Dynamic Credit Allocation Across Market Regimes

Networking call with Michael R. Sacks (O’Connor). This is a research conversation, not a pitch.
Deck: https://claude.ai/artifact/42EYmAgWWk4s44ZVPvCgt9. It has 10 main slides plus 2 appendix slides. Full speaker notes are in each slide’s notes panel.

---

## 1. Sixty-second introduction

> I’m a quantitative researcher. I’ve spent the last several months building a fixed-income and multi-asset
> allocation research platform for an industry research engagement through Columbia. It has a point-in-time data layer on
> WRDS and Federal Reserve data, scenario simulation, portfolio construction and a validation layer, so every number
> can be reproduced from a run ID.
>
> To prepare for our conversation, I pointed that infrastructure at a question closer to what a credit manager
> cares about: does moving between Treasuries, IG and high yield as spreads and volatility change beat a
> static allocation, after costs and out of sample?
>
> The short answer is nuanced. Spread level clearly forecasts credit excess returns, with an out-of-sample R² of
> about 0.3 over 60 years. But a regime-timing rule doesn’t beat static consistently across eras. De-risking
> helps in slow credit crises like 2008, and it doesn’t help in gap shocks or inflation shocks. I’d love to hear how
> your team thinks about turning signals like that into sizing decisions.

---

## 2. Three-to-five-minute walkthrough script (about 600 words)

**[Slide 1: Title]** The question is whether dynamic allocation across Treasuries, IG and HY beats a static mix on a
risk-adjusted basis and in the downside, net of costs, and whether that survives out of sample.

**[Slide 2: Thesis]** The motivation is that the credit premium is state-dependent. Sort months by where the Baa–Treasury
spread sits in its own ten-year range. From the widest third, HY beat duration-matched Treasuries by about 17% over the
next year; from the tightest third, by under 2%. A 60-year public proxy shows the same ordering. A static portfolio
holds constant credit beta through all of that.

**[Slide 3: Platform]** I didn’t build this from scratch. It runs on a platform I built for multi-asset allocation research:
a point-in-time panel of 97 series with publication lags, a block bootstrap, Markov-switching and other scenario
generators, fixed-income analytics, a cost-aware ledger, and bootstrap inference with reproducible run IDs. I reused
most of it and added a credit layer.

**[Slide 4: Regimes]** I used two public signals: is the spread wide relative to its ten-year median, and is it widening
versus six months ago. That gives four regimes. Almost all the credit premium shows up in ‘Recovery’: spreads that are
wide but starting to tighten. ‘Stress’ (wide and widening) is surprisingly positive on average, because spreads
overshoot and snap back.

**[Slide 5: Method]** The rule is a lookup table, fixed before testing: 70% credit in Recovery down to 20% in Stress, with
static at 50%. Signals are observed at month-end and traded the next month. Costs are 10 bp one-way for IG and 25 bp for HY.
There is a matched-exposure benchmark, and testing covers two older eras the rule never saw.

**[Slide 6: Backtest]** 2003–2024: Sharpe 0.71 vs 0.63 for static. But the 95% interval on the difference is −0.10 to +0.28,
the gain is concentrated in the GFC, and on 1963–2002 the same rule loses significantly. So I would not claim
it works as a timing strategy.

**[Slide 7: Stress]** The more useful finding is where it helps. In slow, credit-led sell-offs like 2008 and 2015–16 it
cut drawdowns materially: −2.6% vs −7% in the GFC. In COVID the shock beat the monthly signal. In 2022 and
1979–81, inflation shocks, rotating into Treasuries didn’t protect you, because rates and spreads hurt together.

**[Slide 8: Exposures]** Decomposing returns, credit rather than duration earned the excess. Against static, the rule made about
0.7% a year overweighting HY in Recovery and gave back about 0.4% de-risking in Stress. The value is in buying
wide spreads, not in running from widening ones. Volatility-scaling credit did worse than static, because it
sells at the wides.

**[Slide 9: Extensions]** The natural next step for a credit fund is issuer level. The same infrastructure supports issuer
scoring, cross-sectional factor selection, relative value against fitted curves, DTS-based risk budgeting and
long-short construction. Those are proposals, not built.

**[Slide 10: Findings]** The bottom line: spread level is a real signal; a robust timing rule is not established; protection
depends on the type of shock; and the signal is probably better used for continuous sizing than for regime switches.
I’d be curious how your team approaches that.

---

## 3. Speaker notes (condensed; full versions are in the deck)

| Slide | Point to land | Numbers to have ready |
|---|---|---|
| 1 Title | A research conversation; the answer is nuanced | Monthly data, 1929–2024; primary sample 2003–24 |
| 2 Thesis | The premium is state-dependent; static ignores it | HY next-12m excess +17.0% (wide) vs +1.6% (tight); proxy +3.0% vs −0.3%. Coefficient ≈ 4× pure carry |
| 3 Platform | Real, audited infrastructure, mostly reused | 97 series; ~130 Python checks; prior multi-asset regime result +1.0% CE (CI −5.1% to +6.1%) |
| 4 Regimes | Premium lives in Recovery; Stress is noisy and positive | Recovery HY +21%, IG +6% annualized; regime months 48/112/46/58 |
| 5 Method | A lookup table fixed in advance; overfitting guards | Credit 70/50/35/20%; costs 1–25 bp; 2 out-of-sample eras |
| 6 Backtest | Small, non-significant gain, GFC-driven | Sharpe 0.71 vs 0.63; Δ +0.07 [−0.10, +0.28]; 2014–24 0.17 vs 0.24; 1963–2002 −0.07 [−0.13, −0.02]; turnover 57%/yr; cost 12 bp/yr |
| 7 Stress | Helps in slow credit crises, not gap or inflation shocks | GFC DD −2.6% vs −7.0%; COVID −2.4% both; 2022 −12.9% vs −13.0%; 12m ES 4.7% vs 5.4% |
| 8 Exposures | Credit earned it; Recovery adds, Stress costs | IG rate beta 0.51; HY ≈ 0; spread beta 3.2/7.8; +0.67%/−0.42% a year |
| 9 Extensions | The issuer-level path; proposals only | First project: cross-sectional selection on WRDS Bond Returns |
| 10 Findings | What’s supported, what isn’t, what’s next | Spread-level t = 5.8, OOS R² 0.30; value tilt fails the 1929–62 holdout (−0.12) |
| A Eras | The sign flips across eras | See the forest plot |
| B Signals | Level works; momentum doesn’t; costs | 12-month widening look-back loses in every cell; edge gone at 4× costs |

---

## 4. Likely questions and grounded answers

**Q1. Why Moody’s Baa minus 10-year Treasury, not OAS by rating?**
It is public, point-in-time and goes back to 1919, which is what made the out-of-sample eras possible. ICE BofA OAS on
FRED is restricted to a short public history, so the platform excludes it. The costs are real. Baa–Treasury mixes credit
risk with Treasury-specific moves (a flight-to-quality rally mechanically widens it). FRED’s Baa is a monthly average,
which also attenuates the spread betas. Rating-level OAS and CDX are the first upgrade I’d make.

**Q2. How did you rule out look-ahead bias?**
Every series in the panel carries a publication date. The regime observed at month-end t sets weights for month t+1,
and all thresholds use trailing windows only. The platform has a test that perturbs future returns and checks that
earlier decisions don’t change. One honest caveat: the rate betas used to *define* duration-hedged excess returns for the
descriptive charts are full-sample. They are never used in a trading decision.

**Q3. Why not optimize the weights or use machine learning?**
At index level there are 264 monthly observations and effectively one big credit cycle (2008). Any fitted weights
would mostly fit the GFC, and the out-of-time results show how fragile even a pre-specified rule is. ML earns its keep
where N is large: bond-level or issuer-level cross-sections with thousands of observations per month. That is
where I’d apply it.

**Q4. Is the Sharpe improvement significant? How did you test it?**
No. I used a paired stationary block bootstrap of the two return series (Politis–White block length, minimum three months,
5,000 resamples). Pairing matters because the strategies are highly correlated. The difference is +0.07 with a 95% CI of −0.10
to +0.28. I treat it as not established, and the 1963–2002 result (−0.07, significant) reinforces that.

**Q5. Isn’t the TRACE HY index biased?**
Probably upward. The index is value-weighted from WRDS Bond Returns, and it excludes gapped observations, so bonds that stop
trading around default can drop out before the loss is recorded. HY 2009 shows about +77% against roughly +57% for the ICE
index. That inflates the credit-heavy results. It matters less for the timing comparison, because both strategies hold the
same index. I flag it on the findings slide.

**Q6. Why did de-risking in “Stress” cost money on average?**
Three reasons. Spreads overshoot and mean-revert, so wide-and-widening is often near the peak. A six-month change is a late
signal. And part of the widening in Baa–Treasury is a Treasury rally rather than credit deterioration. De-risking acts
like insurance: it paid in 2008, a protracted crisis, and cost in V-shaped episodes.

**Q7. Volatility-managed portfolios work in equities. Why not here?**
In credit, volatility spikes exactly when spreads are widest and forward returns are highest. Scaling down on volatility
therefore sells credit at the wides. Moreira–Muir’s result relies on volatility rising more than expected returns, and in
credit the expected return rises a lot with volatility. Result: Sharpe 0.46 vs 0.63, ΔSharpe −0.18, CI −0.40 to 0.00.

**Q8. Are your transaction costs realistic?**
For index-level exposure (TRS, ETFs, CDX), 10 bp IG and 25 bp HY one-way is reasonable to conservative. For cash bonds in a
stressed market it is too low. That is why I show 0–4×; the rule’s edge is gone at roughly 4× base costs. Implementation
would use CDX for credit beta and Treasury futures for duration.

**Q9. What happened in 2022, and what does it mean for hedging?**
2022 was an inflation shock with positively correlated rates and spreads. Treasuries lost about 11% and IG fell with them.
Rotating from credit into duration didn’t help, and the same was true in 1979–81 in the proxy. A de-risking rule needs to
know which risk it is cutting. For credit shocks the hedge is CDX; for inflation shocks it is shorter duration or cash.

**Q10. How did you decompose returns into duration and credit?**
I regressed each credit index’s excess return on the 10-year Treasury’s excess return. The beta (IG 0.51, HY about 0) is
the empirical rate exposure, and the residual is duration-hedged credit excess return, which covers carry, spread change and
defaults. IG’s empirical duration (~4 years) is below its modified duration because spreads tend to widen when Treasuries rally.

**Q11. What does the Monte Carlo add beyond history?**
It gives a distribution of 12-month outcomes rather than one path. I resample joint monthly strategy returns with the
platform’s stationary block bootstrap, which preserves cross-strategy dependence. I also checked 6- and 12-month blocks
to keep crisis clustering. Limitation: a bootstrap cannot create shocks that never happened. The platform’s Markov-switching
and Student-t generators are the next step for that.

**Q12. How many variants did you try? Isn’t this data-mined?**
Two pre-specified dynamic rules and an 18-cell sensitivity grid, all reported. I added one post-hoc rule after seeing the
results, labelled it as post-hoc, froze it, and then opened the 1929–62 holdout once. It failed (−0.12, CI excludes zero).
I didn’t promote the best grid cell (the 3-month widening variant) to the headline.

**Q13. What does the framework say about today?**
Answer descriptively, not as advice. As of October 2026 the Baa–10Y spread was about 1.5%, near the 3rd percentile of its
trailing ten-year range (Expansion regime). Historically, forward credit excess returns from the tightest third have been
small (TRACE era: IG ~0.4%, HY ~1.6% over 12 months). The framework would sit at neutral credit with a thin carry cushion.

**Q14. Why a 50% credit static benchmark?**
It is a credit-tilted core fixed-income mix, deliberately credit-heavier than the Bloomberg Aggregate so that the timing
decision is material. To separate timing from average exposure, I also report a static portfolio holding the rule’s
average weights (44% credit). It has the same Sharpe as the static core.

**Q15. What would you work on first on a credit team?**
Cross-sectional selection inside IG and HY on bond-level data: value (spread vs fitted rating/duration curve), momentum,
quality and low-risk, evaluated with the same point-in-time and bootstrap machinery, net of realistic bid-ask costs. Then
DTS-based sizing.

---

## 5. How the data science translates to credit research

| Data science skill | Where it shows up in this work | Why a credit team cares |
|---|---|---|
| Leakage control in time series | Publication-lagged panel; month-t signals trade at t+1; trailing windows; no-look-ahead test | Most credit backtests that fail live fail on look-ahead (filing lags, rating dates, index rebalances) |
| Out-of-sample design | Two untouched eras; a frozen post-hoc rule opened once | Separates a real premium from a story fitted to 2008 |
| Statistical inference | Paired block-bootstrap CIs, Newey–West t-stats, Campbell–Thompson OOS R², Holm/BH tooling | Tells a PM how much to trust a signal before it gets risk |
| Simulation | Stationary bootstrap; Markov-switching and Student-t generators | Tail and scenario risk beyond the one realised history |
| Feature engineering | Spread level vs change, percentiles within trailing windows, duration-hedged targets | Turning raw market data into investable, stationary signals |
| Data engineering and governance | Server-side WRDS aggregation, licence-aware exports, hashed run IDs, reproducible results | Auditability and data-vendor compliance at a fund |
| Communicating negative results | Reporting the failed holdout and non-significant Sharpe | PMs need to know what *doesn’t* work and why |

---

## 6. Three questions to ask Michael

1. **Signal to sizing.** “When a systematic signal like spread level is informative but noisy, how does your team turn
   it into position sizing? Is it an input to the PM, a risk-budget overlay, or a hard constraint?”
2. **Validation bar.** “What does a new credit signal have to show before it touches capital? How do you think about
   out-of-sample evidence and stressed-market liquidity costs, say March 2020, when you evaluate it?”
3. **Where quant adds leverage.** “Between top-down allocation, issuer-level fundamental work and relative value, where
   has quantitative tooling changed your team’s decisions most, and where has it been least useful?”

---

## 7. What is existing, new and proposed

- **Existing platform (reused):** point-in-time panel and publication lags, par-bond repricing model, stationary block
  bootstrap (Politis–White), Markov-switching and Student-t generators, duration analytics, cost ledger logic, prior
  multi-asset regime result (+1.0% CE vs 60/40, CI −5.1% to +6.1%).
- **New for this deck (computed):** credit regime classifier, six strategies on 2003–24, stress episodes, block-bootstrap
  tail risk, duration/credit decomposition, predictive regressions with OOS R², 1963–2002 and 1929–62 tests, the
  sensitivity grid and cost sensitivity. Code: `research/credit_regime_study/analysis.py` and `charts.py`.
- **Proposed (not built):** everything on slide 9.

## 8. Confidentiality and data licensing

- No client data or client-specific results appear in the deck. If asked about the engagement, talk about research
  questions and methods only. The client is not named anywhere in the deck; keep it that way in conversation.
- WRDS data appears only as portfolio-level aggregates and statistics, never as raw index series, in line with the
  platform’s governance rules. The deck is private until you share it.
