# S&P 500 index option (SPX) studies

Two short SPX samples: the original September–December 2022 baseline, where the cost-aware idea started, and an independent August 2019 pilot. Both hedge one short SPX put with SPY shares.

## 2022 baseline: is a small hedge adjustment worth paying for?

This historical simulation follows a short SPX put and chooses how many SPY shares to hold overnight. A statistical hedge accounts for changes in implied volatility. A cost-aware version (one-step) also weighs the risk of keeping the current position against the cost of trading. The [design](PROTOCOL.md) was written before scoring.

Across **14 five-night positions** held in September–December 2022, the cost-aware policy traded **4.8% less SPY by dollar value** than daily delta hedging. It saved **\$33.12** in modeled SPY costs and increased daily hedging error from **\$688.02 to \$698.25**. These data support a modest turnover saving. The uncertainty around the risk difference leaves the ranking open.

![Daily hedging error against total SPY trading cost for the benchmark hedges and five risk settings](../results/cost-risk.png)

| Hedge | Daily error | SPY turnover | SPY cost | Worst net day | Total net P&L |
|---|---:|---:|---:|---:|---:|
| Unhedged | $3,163.51 | $0 | $0 | −$9,070.00 | +$10,690.00 |
| Daily delta | $688.02 | $6.88m | $688.05 | −$2,205.98 | −$5,807.65 |
| Daily statistical | $690.06 | $6.81m | $681.33 | −$2,285.61 | −$4,902.90 |
| Cost-aware statistical | $698.25 | $6.55m | $654.93 | −$2,148.42 | −$4,787.63 |

Names used elsewhere: cost-aware statistical = one-step; daily statistical = full statistical target every day (`daily-full`). In `results/summary.csv` the policies appear as `delta`, `statistical` and `cost-aware`.

Daily error is the sample standard deviation of **gross** daily P&L of the hedged book across 70 intervals. It includes vega, gamma and theta P&L that no SPY position removes, so it measures residual book risk, not hedging error alone. All four policies sold the same puts at the bid and bought them back at the ask, incurring \$2,100 in modeled option spread costs apiece. SPY cost is one basis point each way on the dollars traded. Net P&L includes both costs and cash distributions. The higher net P&L of the cost-aware hedge relative to daily delta was mostly due to different exposures. Trading costs explain only \$33.12 of the \$1,020.02 difference.

The cost-aware minus delta difference in daily error was **+\$10.23**, with a paired 95% episode-bootstrap interval of **−\$19.78 to +\$37.49** (computed from the local ledger; not archived). Fourteen episodes give limited precision. On the cost-aware hedge's worst day, October 4, the short put gained \$3,830 as the market rallied, but the 526-share short SPY hedge lost \$5,975.36. Rebalancing cost another \$3.06, leaving a \$2,148.42 loss (day-level figures from the local ledger). A hedge set using the preceding close can still carry substantial directional exposure.

After each close, the study selects or observes the put, estimates its sensitivity, and chooses the SPY position for the **following** close. The statistical correction estimates the daily relationship between index returns and changes in implied volatility on matched near-the-money puts, over a rolling 40-session window (Hull and White, 2017). The cost-aware policy trades to the edge of a no-trade band. Higher SPY trading costs widen the band; higher estimated SPY variance or greater risk aversion narrow it. Orders depend on fee and risk aversion only through their ratio, so the [15 cost and risk settings](../results/sensitivity.csv) produce seven distinct trade sequences.

The project measures inventory hedging. It does not simulate customer order flow or bid–ask spread capture. The SPX and SPY closes may be asynchronous, quote ages are unknown, and displayed prices are assumed fills. SPY is a proxy for the index. Financing, borrow fees, margin and commissions are omitted. The same historical period was used earlier for a separate pricing study. The [horizon study](METHOD.md#2022-spx-horizon-study-design-as-written) on these 14 positions introduced the final-night and five-night rules. [Primary results](../results/summary.csv) · [HistoricalData.net samples](https://historicaldata.net/samples.html) · [Cboe SPX specifications](https://www.cboe.com/tradable-products/sp-500/spx-options/spx-specifications) · [Hull & White, 2017](https://doi.org/10.1016/j.jbankfin.2017.05.006)

### Reproduce

```bash
python -m pip install -r requirements.txt
python -m hedgelab --download
```

The command downloads two free archives into `data/`, checks both SHA-256 hashes, and writes results to `work/`; `--data /path/to/archives` reuses existing copies. The output includes a trade-by-trade ledger that stays local. The committed `results/summary.csv`, `results/sensitivity.csv` and `results/cost-risk.png` are aggregates.

## August 2019 pilot

This pilot replays one short standard monthly SPX put at a time on independently sourced data. It places four policies on the same option contracts, execution dates and option marks. The source supplies 22 dates, enough for three complete nonoverlapping positions. The preceding close is the decision time and the following close the execution time.

Daily delta produced the lowest realized risk-and-cost score, \$52.42 per held interval. Five-night scored \$66.85, ahead of one-step at \$81.56. Compared with daily delta, five-night spent \$15.98 less on SPY across the three positions, and its daily P&L standard deviation was \$153.59 higher (\$1,085.71 versus \$932.12). Five-night and one-step each traded 4,094 shares in total, but their timing and overnight positions differed. Assumed fills at the quoted option sides contributed \$440 of common spread costs in every policy.

| Policy | Gross daily error | SPY turnover | Modeled SPY cost | Worst net day | Total net P&L | Score per interval |
|---|---:|---:|---:|---:|---:|---:|
| Unhedged | $3,264.24 | $0 | $0 | −$6,745.00 | +$1,380.00 | $532.76 |
| Daily delta | $932.12 | $1,346,021 | $134.60 | −$2,638.07 | +$22.03 | **$52.42** |
| One-step | $1,213.74 | $1,185,895 | $118.59 | −$3,603.32 | −$66.35 | $81.56 |
| Five-night | $1,085.71 | $1,186,186 | $118.62 | −$3,133.29 | +$192.39 | $66.85 |

All three puts expired September 20, 2019; each was sold and repurchased before expiration. All planned sessions and held marks were present. Net P&L includes both trading-cost legs.

| Position dates | Strike | Unhedged P&L | Daily-delta P&L | One-step P&L | Five-night P&L |
|---|---:|---:|---:|---:|---:|
| August 2–9 | 2,955 | −$170.00 | −$723.54 | −$981.38 | −$724.51 |
| August 12–19 | 2,920 | +$3,520.00 | +$781.27 | +$749.09 | +$784.36 |
| August 20–27 | 2,925 | −$1,970.00 | −$35.70 | +$165.94 | +$132.54 |

Five-night reduced daily gross error by \$128.02 versus one-step and earned \$192.39 net versus \$22.03 for daily delta, even though daily delta won on the specified score. These P&L totals reflect exposure across 15 intervals; a profitability claim would need far more observations and validated execution prices. The largest cash-reconciliation residual across the 12 policy/episode books was below \$0.000001. Two runs reproduced all three tables byte-for-byte (local check; not archived). [Summary](../results/august2019/summary.csv) · [Episode results](../results/august2019/episodes.csv) · [Selections](../results/august2019/schedule.csv)

**What the policies know.** Daily delta rounds the vendor's delta-based position, $100\Delta S_{SPX}/S_{SPY}$, to the nearest share; the two optimizers aim at the same target. At each decision the target shock in shares is $100|\Gamma|(S_{SPX}/S_{SPY})^2\widehat\sigma_{SPY}$, with $\widehat\sigma_{SPY}$ the standard deviation of daily SPY dollar changes. For example, gamma 0.002 per index point, a 10:1 SPX-to-SPY level ratio and a \$2 SPY standard deviation give a 40-share shock. The 22 daily option files are too few to fit the volatility-response term used elsewhere. The variance uses the latest 40 SPY daily dollar changes including distributions, ending at the decision date, from the pinned ETF history; trading uses the August sample's own close. Across the 22 dates the two close series differed by at most \$0.23 (source check; not in a committed output). The option fills are the published entry bid and exit ask.

**Source.** The Level 2 Monthly sample from Historical Option Data has one options file, one underlying OHLCV file and one IV summary per trading date in August 2019, checked against a SHA-256 pinned in `hedgelab/spx_august_source.py`. The option rows carry only a date and no displayed size, and the SPY file has one raw daily close without bid, ask or timestamp, so both fills are end-of-day crossing assumptions with possible asynchrony. Standard SPX puts are kept by OCC root (SPXW excluded) and checked against the encoded expiry and strike. [Vendor download page](https://historicaloptiondata.com/sample-files/) · [Vendor format](https://historicaloptiondata.com/data-structure-level2/)

### Design as written

Written before scoring the vendor's public August 2019 sample. This test addresses whether a daily hedge transfers to independently sourced index puts. The sample was chosen for availability. It has end-of-day option bids and asks, session dates and raw SPY closes. The clock, age, displayed option size and SPY bid/ask are unavailable.

- Start on the second session of the file. Enter one short standard SPX monthly put, hold for five overnight intervals, close, and start the next position on the following session. Use every complete block, with expected entry dates August 2, 12 and 20. Select once on the preceding close using the existing 30–60 DTE, nearest-to-45-days then nearest-to-ATM rule. Require a valid delta, gamma, IV and positive uncrossed or locked quote. Do not substitute contracts after selection. Report any incomplete cases.
- Use the published option bid on entry, ask on exit and midpoints for intermediate marks. Trade the SPY hedge at the source's raw close with a modeled one-way 1 bp fee. A position set at one close earns the following interval. Credit cash distributions on carried shares. Ignore interest and margin as in the primary lab.
- Compare unhedged, daily vendor delta rounded to shares, the existing one-step cost-aware optimizer, and the five-night integer optimizer. All use the same delta target, 100 × put delta × SPX/SPY. The short history precludes training the original volatility-response estimator. Use the prior 40 SPY close-to-close dollar changes including distributions through the decision day, with sample variance from the pinned ETF stock archive. The five-night recursion uses a decision-day local approximation to daily target-share uncertainty: 100 × absolute put gamma × (SPX/SPY)² × the standard deviation of those dollar changes, holding gamma, volatility and the index-to-ETF ratio fixed for this planning step. Use the existing risk coefficient 0.0001 and existing target-shock quadrature. Never use a later Greek or volatility estimate to plan an order.
- Report episode count, intervals, gross daily error (sample SD), net P&L, both cost legs, worst net day, turnover, and the existing risk-and-cost score. Check every terminal result against opening premium minus closing premium, hedge trade cash flows, carried dividends and modeled SPY fees. Report all three episodes including unfavorable results. Three blocks support a descriptive comparison only. A full paired-clock SPX validation still requires dated quotes on both legs across complete episodes.

### Reproduce

```bash
python -m pip install -r requirements.txt pyarrow==19.0.1
python -m hedgelab.august_study --download
```

To use local copies, pass `--archive /path/to/Sample_L2_2019_August.zip --history /directory/containing/underlying_prices.parquet`. Both are checksum verified. The runner writes the selections, per-episode statistics and aggregate results to `work/august2019/` and reconciles each book's net P&L against signed option and SPY cash flows, dividends and fees. [SPY estimation archive](https://github.com/anahatsingh-ui/options-dataset-hist/tree/37f6c456fe1a4775c875673fb8ef907d5cd2fd66/spy)
