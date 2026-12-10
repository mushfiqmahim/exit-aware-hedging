# Execution checks

The model chooses an integer SPY position from the previous close. The hedge trades at the next close and pays a modeled one-way fee of 1 bp. The short option opens at the bid and closes at the ask. The checks below ask how much those assumptions matter: whether the accounting holds, which option mark and SPY price are used, what crossing a quoted spread costs, and how often a fresh two-leg quote exists. None of them changes the policies' orders. The designs, written before scoring, and the outstanding data request are in [EXECUTION_DESIGNS](EXECUTION_DESIGNS.md). Fee uncertainty has a closed form and is covered in [SPY2024](SPY2024.md#fees-replaying-the-same-orders).

| Evidence | What it can measure | What the data leave open | Section |
|---|---|---|---|
| Independent cash accounts, 2022 SPX and 2024 SPY | Whether every book reconciles; effect of bid, mid or ask option marks | Intraday and stale-quote effects | [1](#1-accounting-and-option-marks) |
| 2022 SPY minute trades | Change in P&L when identical orders are marked at other prices near the close | The bid and ask available for those orders | [2](#2-2022-spx-moving-the-spy-price) |
| October 2013 and 2023 SPY quotes (LEAN, NYSE National, Cboe) | Repricing dated hedge orders at a quoted side | Quote age on some dates, fill probability, other regimes | [3](#3-dated-quote-replays) |
| August 19, 2025 ThetaData tick sample | How often both legs have a fresh, sized quote, over 389 clocks | Stock ticker and size units, true side update times, fills | [4](#4-2025-tick-sample) |
| 2022 paired quote replay | Full repricing of the 14 SPX positions on both legs | Not run: no qualifying data yet | [5](#5-paired-2022-quote-replay-status) |

The independent [August 2019 SPX pilot](SPX.md#august-2019-pilot) also tests execution on dated option bid/ask marks. Numbers marked "one-off check" come from a check run once during development that no committed output reproduces ([provenance labels](DATA_SOURCES.md#provenance-labels)).

## 1. Accounting and option marks

A separate cash account for each episode debits share purchases at the raw close, pays or receives the ex-date distribution on overnight shares, credits the option bid × 100 at entry and debits the ask × 100 at exit. All **141 episode-policy accounts** ended flat and matched their recorded cash P&L within \$0.00000001, and midpoint-marked daily changes reconcile row by row (one-off check). Each decision date was the previous market session. The datasets' 127 and 252 underlying session dates match the NYSE calendars for 2022H2 and 2024, including early closes. [NYSE 2022 calendar](https://ir.theice.com/press/news-details/2021/NYSE-Group-Announces-2022-2023-and-2024-Holiday-and-Early-Closings-Calendar/default.aspx) · [NYSE 2024 calendar](https://ir.theice.com/press/news-details/2023/NYSE-Group-Announces-2024-2025-and-2026-Holiday-and-Early-Closings-Calendar/default.aspx)

The primary daily error uses quote midpoints. Revaluing each open option at the bid every day, then at the ask, leaves round-trip net P&L unchanged but moves intermediate daily P&L:

| Panel and outcome, five-night vs one-step | Bid marks | Midpoint marks | Ask marks |
|---|---:|---:|---:|
| 2022 SPX change in daily gross hedging error | −$2.33 | −$2.45 | −$2.56 |
| 2024 SPY change in daily gross hedging error | −$52.33 | −$52.36 | −$51.83 |
| 2024 SPY change in risk-and-cost score per interval | −$0.40 | −$0.46 | −$0.52 |

The relative 2024 daily-error reduction ranges from 27.5% at the ask to 32.0% at the bid. The five-night policy's worst net day ranges from −\$844.42 to −\$1,065.65 across these conventions. The median 2024 option spread across the 198 selected episode-date marks was \$4 per contract and the widest \$367 (one-off check). Run `python -m hedgelab.execution_audit --download`. [Execution audit results](../results/execution-audit.csv)

The audit also fixed two implementation details: first-night cost components now match first-night net P&L (published scores already used the correct costs), and equal-maturity ties are broken in the order the design states. Both tie-break orders selected the same contract on all 11 tied dates (one-off check). The 70 vendor SPX deltas used for 2022 decisions were reconstructed from same-expiry put–call parity to within 0.000001; the discounted-forward derivative would have differed by up to 0.00304 (one-off check).

## 2. 2022 SPX: moving the SPY price

These analyses keep the 14 September–December 2022 SPX positions (70 held intervals, 84 order dates), their option cash flows, dividends and signed share orders fixed and change only the SPY price used for each order. They concern total simulated net P&L, which mostly reflects the policies' different directional exposures, not hedging quality.

| Same-day trade-price reference | Five-night net change vs its daily-close replay | Five-night minus daily delta, risk-and-cost score (\$/interval) | Five-night minus daily delta, net P&L (\$, total) |
|---|---:|---:|---:|
| Daily reference | $0.00 | −0.0366 | +1,314.61 |
| Last trade of final regular minute | +$117.58 | −0.0280 | +1,310.42 |
| First trade of minute starting 1 min before close | +$315.84 | −0.0998 | +1,291.95 |
| First trade of minute starting 5 min before close | +$64.73 | −0.4252 | +1,340.51 |
| First trade of minute starting 15 min before close | −$507.19 | −0.3773 | +1,298.53 |

Five-night's score advantage over daily delta stayed positive at every reference, while daily delta had lower gross daily error at every clock. At the 15-minute reference the five-night book moved by −\$507 but its gap to daily delta by only −\$16.08. At the five-minute reference its orders saw \$3,924.16 of adverse and \$3,989.11 of favorable cash moves; the net \$64.95 fell to \$64.73 after a \$0.21 rise in modeled fees. Episode-level changes ranged from −\$651.34 to +\$908.02. The stock archive's one-minute bars are checked against the XNYS calendar, and every targeted minute must have positive volume; trade bars give neither a standing bid or ask nor a fill. [Strategy summaries](../results/timing/summary.csv) · [Paired differences](../results/timing/contrasts.csv) · [Episodes](../results/timing/episodes.csv)

### Common-price bounds and the closing window

Allowing one common SPY price per session anywhere between the lowest and highest trade in the final 1, 5 or 15 minutes, five-night's lead in net P&L stayed positive: at 15 minutes its least favorable value was \$536.72 over daily delta and \$114.89 over one-step (from \$1,314.61 and \$294.60 at the close). A follow-up written after that result widened the window a minute at a time; the lower bound first turns negative at 50 minutes against daily delta and 60 minutes against one-step. These are bounds on directional P&L under a shared price, not on spreads or fills. [Aggregate bounds](../results/paired-timing-bounds/summary.csv) · [Episode-level bounds](../results/paired-timing-bounds/episodes.csv) · [Window curve](../results/timing-frontier/curve.csv) ([figure](../results/timing-frontier/frontier.png))

## 3. Dated quote replays

This separates which shares a policy ordered (fixed from the prior close) from where those shares could have been priced. For signed order $q$, close $S$, bid $B$, ask $A$ and midpoint $M$, timing relative to the close costs $q(M-S)$ and crossing the displayed side adds $\lvert q\rvert(A-B)/2$; both replace the 1 bp proxy. Missing displayed size is labeled unknown, and insufficient size suppresses the whole-order result. Fills remain hypothetical, and clocks, sources and venues are never combined.

**October 2013, one complete episode.** A separately scheduled five-night SPY put was opened on October 4, 2013, so that all six sessions have LEAN quotes. The October 3 signal selected the \$168 put with the legacy November 16 Saturday expiry. Daily delta sold 51 shares on entry and then traded +6, −6, −9, 0 and +60; displayed size covered each order. Five-night held zero shares throughout, so its \$99 net P&L is all option P&L.

| Policy | Active orders / dates | Shares traded | Original 1 bp charge | Quoted-side crossing cost | Midpoint timing cost | Original net | Quote-reference net |
|---|---:|---:|---:|---:|---:|---:|---:|
| Daily delta | 5/6 | 132 | $2.23 | $0.66 | $0.21 | −$26.74 | −$25.38 |
| Five-night | 0/6 | 0 | $0 | $0 | $0 | $99.00 | $99.00 |

The reconstructed stock cost was \$0.87 on 132 shares, a \$1.36 cash improvement over the proxy for this one episode. The 2013 order digest `b11220a78b30617315c94b10bdb162d6e8ea9421828ee5785eb950804ae3a6a8` can be recomputed from the published order list with `hedgelab.quote_match.digest_orders`. [Episode totals](../results/quote-match/episode-2013.csv) · [2013 digest](../results/quote-match/order-digest-2013.txt)

**2023, individual dates.** On August 3 the closing-minute LEAN quote matched two exit orders (daily delta bought 43 shares, five-night 12), both covered by the quoted ask size. On August 25 the Cboe 15:45 snapshot matched a nine-share daily-delta sale; underlying size is unknown. On October 2 the NYSE National quote, about 19 ms old at the close, covered a two-share daily-delta sale. On October 3 both policies bought back their shares (51 and 42) against a venue quote about 1 ms old, with enough displayed size. The per-order cost components stay local, because one order's components with the public close would reveal the vendor's bid and ask. [Orders and size checks, without prices](../results/quote-match/dated-orders.csv)

### LEAN SPY quote bars

QuantConnect's LEAN data sample has seven daily SPY minute-quote archives: October 4 and 7–11, 2013 and August 3, 2023, which LEAN attributes to AlgoSeek consolidated SIP data. The reader uses the closing bid and ask of the bar starting at 15:59; the half-spread in bp is 10,000 × (ask − bid) / (ask + bid).

| Session | Final-minute quoted half-spread (bp) |
|---|---:|
| 2013-10-04 | 0.30 |
| 2013-10-07 | 0.30 |
| 2013-10-08 | 0.30 |
| 2013-10-09 | 0.30 |
| 2013-10-10 | 0.59 |
| 2013-10-11 | 0.29 |
| 2023-08-03 | 0.11 |

All 2,730 expected regular-session bars had positive two-sided prices and sizes; 18 were locked. The final-minute spread was one cent on six dates and two cents on October 10. For October 7–11, one-second bars and raw ticks agree with the minute file (checked locally; tick-level fields are not published); the last side updates arrived 1 to 24 ms before the close (median 5), all regular condition, and on three dates the bid and ask came from different venues. These spreads calibrate one cost component on seven dates. [Session profile](../results/spy-quote-profile.csv) · [Tick-age summary](../results/spy-tick-age-summary.csv) · [Pinned sample](https://github.com/QuantConnect/Lean/tree/58c3d0e53eae4e39b51afab36c58bba6a5fdd680/Data/equity/usa)

### NYSE National venue quotes (October 2–3, 2023)

NYSE's TAQ samples include NYSE National BBO files with sizes in shares and nanosecond matching-engine timestamps. The reader checks the file digest, gzip checksum, sequence numbers and time order, and uses the last quote strictly before 16:00 in a core session without a halt. The last quotes arrived about 19 ms (October 2) and 1 ms (October 3) before the close; the venue spreads were 11 and 8 cents. The files held 437,048 and 475,241 SPY quote updates and six status messages each. One venue can quote wider than the consolidated market. [Venue profile](../results/nyse-national-spy-profile.csv)

### Cboe 15:45 snapshot (August 25, 2023)

Cboe's DataShop sample has the standard SPX put chain and a simultaneous SPY quote; its 7,630 SPY option rows repeat one ETF quote. The SPY half-spread was about 0.23 bp of the midpoint. For the put chosen by the study's rule, the option half-spread cost \$40.00 per contract. A same-snapshot delta hedge implies shorting 444 shares; crossing the ETF bid would cost \$4.44 against the midpoint, versus \$19.57 under the 1 bp charge, for a joint quoted cost of \$44.44.

| SPX put selection | Contracts | Median option half-spread per contract | Median ETF half-spread per hedge | Median combined one-way cost |
|---|---:|---:|---:|---:|
| All eligible, 30–60 days to expiry | 297 | $20.00 | $1.60 | $21.60 |
| Strikes within 3% of the index | 53 | $40.00 | $4.44 | $44.69 |
| Study selection rule | 1 | $40.00 | $4.44 | $44.44 |

Of 326 standard SPX puts in the window, 297 pass the two-sided, size and Greek screens. The SPY fields have no displayed size, and neither leg has a quote-update timestamp. [Rounded output](../results/spx-snapshot.csv)

## 4. 2025 tick sample

ThetaData's public sample supplied one session (August 19, 2025) of standard SPX option quotes and an unlabeled stock quote stream that is [identified as SPY](DATA_SOURCES.md#thetadata-sample-identity) by two checks. The September 19 put nearest the [previous SPX close of 6,449.15](https://fred.stlouisfed.org/data/SP500) had a 6,455 strike. At every minute from 09:31 through 15:59 New York time the study attempted a hypothetical sale of one put and 500 shares (a capacity test, not a strategy order).

| Sequential screen across 389 clocks | Message timestamps | Last visible changes on all four sides |
|---|---:|---:|
| Both full quote states unique, two-sided and firm | 286 | 286 |
| Enough displayed bid size, assuming 100 shares per stock size unit | 185 | 185 |
| All required timestamps identifiable | 185 | 26 |
| All required timestamps at most 1,000 ms old | 158 | 17 |
| Also within 100 ms of one another | **57** | **2** |

Before the size screen, 85 of the 286 joint states passed the message-based age and skew tests and three passed both visible-change tests. A full BBO message can arrive while one side is unchanged, so the stricter branch requires a change in each side's own price, size, venue or condition. If one reported stock unit is one share, zero of 389 clocks support the 500-share sale. [Screen counts and conditional costs](../results/public-tick/screens.csv) · [Coverage and disorder counts](../results/public-tick/coverage.csv)

For the 185 size-qualified clocks the mean midpoint-to-bid cost was \$39.41 per hypothetical sale (\$36.89 option, \$2.51 stock) and the median \$37.50. It was \$35.66 for the 57 message-screened clocks and \$30.00 for the two visible-change clocks. At 15:59 the last option report preceded the cutoff by 43 ms and the last stock report by 1 ms; the stock's last millisecond held 12 reports that disagreed on bid size (one-off check), so it failed the full-state screen. In the stock file 186 records fell behind the latest earlier timestamp, by at most 24 ms; none crossed a tested cutoff. [15:59 ages and flags](../results/public-tick/close-minus-one.csv)

## 5. Paired 2022 quote replay: status

**Coverage: 14 positions planned, zero with a complete market-data extract.** The 56 policy/episode cash accounts were verified and the replay was run on an empty event file to check how absent evidence is reported; the zero is input coverage, not a measured failure rate. A complete replay needs four independently dated quote sides with size at each cutoff, which no checked public sample supplies. The [84-session request CSV](../results/quote-request.csv) and the [data request](EXECUTION_DESIGNS.md#data-request-for-the-14-spx-positions) specify what would close the gap. [Coverage result](../results/paired-quotes/coverage-summary.csv)

## Design as written

Written before these checks were scored. The text is unchanged apart from names.

The starting observation is a close 2024 ETF comparison: daily delta and the five-night policy traded different amounts and had nearly the same score at a modeled one-basis-point cost. This extension tests how much of that result depends on the clock, quoted spread and cost assumed when the orders are chosen. It follows the historical studies and is an execution diagnostic.

1. Seek fresh, consecutive timestamped SPX AM option and SPY hedge quotes. A complete independent test needs the prior signals, all fill and mark dates for each five-night position, an explicit clock, consistent contract identity, and coverage for both legs. Report partial snapshot evidence separately. Use actual displayed sizes where available. A quoted price alone cannot establish a fill.
2. Using market-data samples, estimate the cost of crossing from midpoint to the displayed side in dollars and basis points. Count underlying time observations once even if repeated on many option rows. At a matching clock, compare eligible SPX monthly puts (30–60 days remaining) and the SPY hedge quote. Keep snapshots with conflicting prices, stale/unknown age, missing sizes or unmatched dates explicitly identifiable. No extrapolation of a snapshot into multi-day observed fills.
3. Hold the 2022 SPX study's orders fixed and vary the SPY execution reference over the closing minutes of regular trading. Align to the session close, including early closes. Keep option fills at their original end-of-day quote assumptions. This isolates one leg. Report the signed cash effect of a different trade-price reference; minute trades have no known available size at that price.
4. On the separate 2024 SPY option study, test one-way **planning** costs and **charged** costs independently on the fixed grid 0.10, 0.25, 0.50, 1.00 and 2.00 basis points. Every decision uses the planning rate and prior-close inputs. Reprice the resulting hedge orders at each charged rate. Use the original risk coefficient, simulation clock, option book and score. Report the gross hedging error, realized SPY turnover, cost, net P&L and score. Compare five-night to daily delta and to the original one-basis-point plan. Compare equal rates on the diagonal with a fixed one-basis-point planning rule. These are hypothetical rate scenarios even if a grid point is close to an observed quote.

## Reproduce

Install with `python -m pip install -e ".[research]"`. Studies download pinned inputs into `data/` and write full output to `work/`; `python -m hedgelab.publish` then writes the reduced files committed under `results/`.

```bash
python -m hedgelab --download                      # original 2022 ledgers
python -m hedgelab.horizon_study --download        # horizon ledgers
python -m hedgelab.execution_audit --download
python -m hedgelab.timing_replay                   # fixed minute references
python -m hedgelab.paired_timing_bounds --output work/paired-timing-bounds
python -m hedgelab.timing_frontier                 # 1-210 minute windows
python -m hedgelab.spy_quotes --download --tick-output work/spy-tick-age.csv
python -m hedgelab.nyse_venue --download
python -m hedgelab.spx_snapshot --download
python -m hedgelab.quote_match freeze --download
python -m hedgelab.quote_match replay --download --supplement work/nyse-national-spy.csv
python -m hedgelab.public_tick_study --cache work/theta --download
python -m hedgelab.theta_identity --download
python -m hedgelab.quote_request --output work/quote-request.csv
python -m hedgelab.publish
```

The paired replay takes normalized quotes and a provenance manifest: `python -m hedgelab.paired_quotes --quotes data/paired/events.csv --manifest data/paired/source.json --download` (format in [EXECUTION_DESIGNS](EXECUTION_DESIGNS.md#replay-input-format)).
