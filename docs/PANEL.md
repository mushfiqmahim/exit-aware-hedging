# Nine-year SPY panel, 2010–2023

Compared with one-step, the five-night policy had lower daily gross P&L volatility **and higher SPY trading expense in all nine analyzable years**. Which trade-off was preferable depended on the year. At the fixed risk preference, its equal-year mean score was \$0.0496 per held interval lower than one-step. It won five years and lost four, one of them (2012) by \$0.0001 per interval. In 2012–2014 and 2016 the one-step policy traded 0–138 shares in the whole year, so those comparisons are close to five-night versus no hedge. In 2015 its advantage was \$0.2114 per interval. In 2016 it paid enough extra in trading costs to raise the score by \$0.0589.

The [analysis plan](#analysis-plan-as-written) was written before scoring. The git history was created later, when the project moved from RunPod, so it cannot date the plan (see the README's History note). The 2024 SPY study supplied the research question and stays outside the panel. Across 304 one-contract positions and 1,520 daily hedging intervals, the results count each calendar year equally. Lower scores are preferred. The score combines mean realized SPY trade cost and half of the chosen risk aversion times the sample variance of gross marked daily P&L. Averaging daily variances matches an episode-level mean–variance criterion only when daily hedged P&L is serially uncorrelated within an episode. Policies with wider no-trade bands carry more persistent residual delta, so an episode-level variance would penalize them somewhat more.

![Five-night minus daily delta and minus one-step, by year, split into fee and risk changes](../results/spy-panel/tradeoff.png)

| Five-night versus comparator | Years with lower five-night score | Mean score difference, \$/interval | Mean omitting 2022 |
|---|---:|---:|---:|
| One-step optimizer (primary) | 5/9 | −0.0496 | −0.0491 |
| Final-night only | 5/9 | −0.0472 | −0.0487 |
| Full statistical target every day | 9/9 | −0.1339 | −0.1288 |
| Daily delta (vendor delta, rebalanced daily) | 8/9 | −0.1005 | −0.0948 |
| Full statistical target on entry, then one-step | 9/9 | −0.0878 | −0.0892 |
| Five-night optimizer on entry, then one-step | 6/9 | −0.0119 | −0.0098 |
| Whalley–Wilmott band around the full target (added after scoring) | 6/9 | −0.0181 | −0.0170 |

The plan named five-night minus one-step as the primary comparison and asked for year counts, the range and leave-one-year-out means. The tests in this paragraph were added after the panel was scored. A paired t-test on the nine annual differences (8 degrees of freedom), with Holm's adjustment across all comparators in the table, leaves three significant at 5%: daily delta (t = −4.32, unadjusted p = 0.003), the full statistical target every day (t = −5.28, p = 0.0007) and the full target on entry (t = −4.69, p = 0.002); the adjusted values are in the tests file. The one-step comparison is not significant (t = −1.74, unadjusted p = 0.12), and neither are the final-night, matched-entry and Whalley–Wilmott comparisons (Whalley–Wilmott t = −1.19, unadjusted p = 0.27). Exact Wilcoxon signed-rank p-values agree in direction (one-step 0.25, daily delta 0.008, full target daily 0.004, full target on entry 0.004, matched entry 0.10). One-step itself did not beat daily delta reliably: −\$0.051, t = −1.31, p = 0.23, lower in 7 of 9 years. [Across-year tests](../results/spy-panel/across-year-tests.csv) · [One-step vs daily delta](../results/spy-panel/other-tests.csv) · [Mean scores](../results/spy-panel/mean-scores.csv) (from `python tools/across_year_tests.py`)

Making just the first decision like the five-night optimizer reduced its remaining equal-year mean advantage over the one-step policy from \$0.0496 to \$0.0119 ([by year](../results/annual-comparison.png)). This is a comparison of two complete paths; inventories set at entry affect later trades. Full daily statistical hedging had lower average yearly daily error (\$30.85 versus \$67.99 for five-night), and higher average yearly trading costs (\$91.56 versus \$39.45). Ranking policies by trading costs, risk, net P&L, and the specified combined score answers different questions.

Leaving out any one included year leaves the primary mean difference between −\$0.0632 and −\$0.0294 per interval. The 2022 panel year shares market dates with the SPX pilot. In dollars per year of holding one contract, five-night's mean difference was −\$17.12 against daily delta and −\$8.32 against one-step, beside \$122–\$455 of option spread cost per year. [Annual outcomes](../results/spy-panel/annual.csv) · [All contrasts](../results/spy-panel/contrasts.csv) · [Year-deletion results](../results/spy-panel/leave-year-out.csv) · [Dollars per year](../results/spy-panel/annual-dollars.csv)

## Leaving the option book unhedged

At the same risk preference, the five-night hedge reduced daily gross error versus the unhedged book in all nine years. Its daily error averaged **66.3% of unhedged error** when each year's ratio receives equal weight. Its combined score improved in five years and deteriorated in four. The one-step hedge's error averaged 81.2% of unhedged error. It improved the score in five years, tied in 2013 and 2014 when it made zero share trades, and deteriorated in two. In the separate 2024 SPY study, daily error was \$252.10 unhedged, \$175.24 one-step and \$122.88 five-night. Their scores were \$3.178, \$1.977 and \$1.521 per interval.

At λ = 0.0001 per dollar the unhedged book scored at least as well as every hedge in 2012, 2013, 2014 and 2016, the four years in which five-night scored worse than one-step. In those years leaving a one-contract short put unhedged is close to score-optimal, so the one-step comparison there says little about horizon planning. [Unhedged comparison](../results/spy-panel/unhedged.csv) · [Loss years](../results/spy-panel/one-step-loss-years.csv)

Reproduce with `python -m hedgelab.unhedged --download`. Existing panel and 2024 option archives can be supplied with `--data` and `--etf-data`.

## Sensitivity: scaling risk aversion to SPY's price

Post-hoc design, specified after the primary panel results. It was motivated by the observation that the four years in which five-night lost to one-step were low-price years in which one-step barely traded. One-step's no-trade half-width, κ/(λ·S·σ²) in shares for a one-way fee rate κ and daily return variance σ², grows as the SPY price S falls. The \$500 reference and the 1/S scaling are one of several reasonable normalizations, none tested here.

Use exactly the complete years in the primary panel, with its positions, selection rule and coverage audit. For each year take the raw SPY close immediately preceding its first scheduled March entry. Set the year's risk coefficient to 0.0001 per dollar × 500 / that close, fixed within the year for every decision and for the measured risk penalty. Scale each annual dollar score by \$500 divided by the same close, then compare five-night to one-step and daily delta. There is no tuning or additional exclusion.

| Five-night minus benchmark | Fixed-dollar mean, actual \$/interval | Fixed-dollar years lower | Normalized mean, reference \$/interval | Normalized years lower |
|---|---:|---:|---:|---:|
| One-step | −0.0496 | 5/9 | −0.3241 | 9/9 |
| Daily delta | −0.1005 | 8/9 | −0.0225 | 7/9 |

Relative to one-step, all nine normalized annual differences were negative, ranging from −\$0.511 to −\$0.049. Daily delta had the lower normalized score in 2010 and 2016, with five-night differences of +\$0.187 and +\$0.359. The average edge over daily delta is small.

Why scale the coefficient as well as the score? Write $f=500/S_0$, where $S_0$ is the preceding close. Multiplying every observed P&L and cost by $f$ multiplies variance by $f^2$, so a score at reference-price scale equals

$$
 f\,\overline C + \tfrac12\lambda_0 f^2\operatorname{Var}(P)
 = f\,[\overline C + \tfrac12(f\lambda_0)\operatorname{Var}(P)].
$$

The right-hand expression is why the year's trades are chosen at $f\lambda_0$ before the reported score is rescaled. Run `python -m hedgelab.price_scale --data data/spy-panel`. [Annual results](../results/spy-panel/price-scale.csv)

## Sensitivity: restoring the years with one missing mark

The primary panel required every needed mark on every selected contract. Two calendar-complete years each had one position with a missing mark. This post-hoc analysis restores the remaining evaluable positions in those two years and leaves the nine-year panel as the primary result. It leaves out the whole episode when its selected contract lacks a required mark; no alternative contract or mark is substituted. If quote availability is related to market conditions, the available-case estimate can be biased.

| Year | Evaluated | No eligible put at selection | Missing held quote |
|---|---:|---:|---|
| 2017 | 33 | 1 | May 5 on the May 1 position, selected April 28 |
| 2021 | 32 | 2 | September 17 on the September 15 position, selected September 14 |

The two years add 65 positions to the primary 304. Each year has equal weight.

| Reference | Primary 9-year mean | Expanded 11-year mean | Years favoring five-night, expanded |
|---|---:|---:|---:|
| Daily delta | −0.1005 | −0.1248 | 10 / 11 |
| Full daily statistical target | −0.1339 | −0.1654 | 11 / 11 |
| One-step | −0.0496 | −0.0619 | 6 / 11 |
| Full statistical entry, then one-step | −0.0878 | −0.1139 | 11 / 11 |
| Five-night entry, then one-step | −0.0119 | −0.0090 | 6 / 11 |

In 2017 the five-night policy held zero SPY shares throughout the observed episodes: at this risk penalty, avoiding hedge cost is attractive in a low-risk year. Run `python -m hedgelab.available_cases --download`; pass a freshly run primary panel with `--primary`. [Exclusions and dates](../results/available-cases/excluded-episodes.csv) · [Additional years](../results/available-cases/extra-years.csv) · [Expanded comparisons](../results/available-cases/expanded-contrasts.csv)

## Which data entered the experiment?

- Planned years were 2010–2023 and 2025. The included years were 2010–2016, 2022 and 2023. Every year started its first six-session block on its first March trading session after a January–February warm-up. There were 315 scheduled entries in the included years. Eleven had no eligible put at selection. All 304 selected positions had complete qualifying held marks. Gaps in the panel, especially the absence of 2020, restrict what it can establish across market environments.
- In 2018, 2019 and 2020, each option archive omitted one expected stock-market session: November 6, September 3 and June 23 respectively. Both 2025 archives stop December 12, omitting the final 12 expected sessions. The plan's coverage rule excludes these years for an incomplete calendar.
- Two more years failed held-mark requirements. The selected 2017 position entered May 1 and had no usable mark (missing or crossed) on May 5. The selected 2021 position entered September 15 and had no usable mark on September 17. The plan calls a missing mark a data failure and forbids substitution; it does not say whether to drop the episode or the year. The whole year was dropped, and the [sensitivity above](#sensitivity-restoring-the-years-with-one-missing-mark) restores the other positions. [Coverage by year](../results/spy-panel/coverage.csv) · [Scheduled selection and held-mark exceptions](../results/spy-panel/skips.csv)
- All input files derive from the same pinned archive as the [2024 study](SPY2024.md). Option dates and raw underlying dates must both match the NYSE (XNYS) session calendar. Days to expiry use the contract's stated expiration, and all simulated exits are weeks ahead of it.¹
- The same one-contract sizing and dollar risk coefficient were carried across years. SPY's price level changed over this period, so one contract is not constant dollar exposure. The archive supplies historical quotes and model Greeks without a verified exchange-level audit trail. Fills, fees, early exercise and financing follow the limitations of the 2024 study.

¹ Before February 2015 the monthly code used the Saturday following the third Friday. Afterward the permitted codes include the third Friday, or its preceding exchange session when closed, and grandfathered Saturday codes. [OCC transition approval](https://www.sec.gov/files/rules/sro/occ/2013/34-69772.pdf) · [Pinned archive](https://github.com/anahatsingh-ui/options-dataset-hist/tree/37f6c456fe1a4775c875673fb8ef907d5cd2fd66/spy)

## Reproduce

```bash
python -m pip install -e ".[research]"
python -m hedgelab.multiyear --download
python tools/across_year_tests.py   # reads committed results/spy-panel/annual.csv
```

The panel command downloads about 0.5 GB once, verifies every SHA-256 hash, processes one yearly file at a time, and writes aggregate outputs to `work/spy-panel/`. Use `--data DIR` to reuse the 15 annual option files plus `underlying_prices.parquet`.

## Analysis plan as written

Written before the panel was scored. The text is unchanged apart from names and links.

This design follows the 2022 SPX and 2024 SPY analyses, which informed the strategy. The question is whether the five-night rule earns its added complexity when tested against simple hedges across other calendar years at a fixed risk preference. No year is selected by strategy performance.

**Population and timing.** Use all complete calendar years in 2010–2023 plus 2025 from the same pinned SPY mirror as the 2024 ETF study. January and February supply the initial estimation window. The first March session is the first scheduled entry, followed by the original six-session cadence through the last complete episode. Validate year-end coverage against the trading calendar, then record incomplete years and any missing data. Keep skipped selection dates on the schedule. A missing required mark for an open position is a data failure, not grounds to substitute another contract. Allow legacy standard monthly Saturday expiry codes and exchange-holiday shifts; document the rule and source checks. Keep the 30–60 DTE eligibility, 45-day maturity target, causal next-close execution, raw SPY plus dividends, one option contract, one-basis-point modeled hedge costs and risk aversion 0.0001/USD. The 2022 ETF shares some market dates with the earlier SPX pilot. Provide a sensitivity excluding 2022. The 2024 ETF study stays separate.

**Endpoints and comparisons.** Primary comparison is five-night minus one-step, using the realized dollar risk-and-cost score per interval defined in the [horizon study design](METHOD.md#2022-spx-horizon-study-design-as-written). Compute each year's score first, then use the unweighted mean difference across complete analyzable years. Report every included year's count, error, SPY trading expense, score and net P&L, and document every coverage failure. Report the fraction of years with lower scores, the range, and a sensitivity omitting each year. These are paired historical comparisons, not independent live trials.

Compare final-night only, daily full statistical hedge target, and daily delta at the same stated risk preference, and include full entry followed by one-step if available. Keep all benchmark trade sizes fixed by their own decision rule; do not calibrate them to realized volatility or trade counts. A lower five-night score against one-step alone establishes only that comparison. The historical P&L and risk measures are for a short simulated option book.

## Whalley–Wilmott benchmark (added after scoring)

This benchmark was added after the panel results above. Its design and expected outcome were written down before the panel data were downloaded for this run. Each night the hedge moves to the nearer edge of a Whalley–Wilmott no-trade band, half-width $H=(3\kappa S\Gamma^2/(2\gamma))^{1/3}$ shares, centred on the same full statistical target the other optimizers use. The mapping is $\kappa S$ = the 1 bp one-way fee per share, $\gamma = \lambda = 0.0001$ per dollar, and $\Gamma$ recovered from the vendor delta and implied volatility (`model.gamma_shares`, `benchmarks.ww_half_width`, `benchmarks.band_move`). Rerunning the panel with this policy left every other row of the result files unchanged.

Five-night scored lower in 6 of 9 years (mean −\$0.018 per held interval; every leave-one-year-out mean is negative). The expectation was that Whalley–Wilmott would be hardest to beat in low-price years such as 2013. It was the reverse: in 2013 Whalley–Wilmott traded 2,712 shares against five-night's 460 and scored 0.301, worse than leaving the put unhedged (0.213). The band ignores the known exit, so it keeps paying to enter and unwind each five-night position; this comparison mostly measures the value of knowing the exit date. [Annual results](../results/spy-panel/annual.csv) · [Leave-one-year-out](../results/spy-panel/leave-year-out.csv)
