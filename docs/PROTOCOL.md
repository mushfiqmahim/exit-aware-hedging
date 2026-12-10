# 2022 SPX baseline: research design

Written before the 2022 SPX baseline was scored and kept as written. Results are in [SPX](SPX.md#2022-baseline-is-a-small-hedge-adjustment-worth-paying-for). "Daily textbook hedge" here is daily delta, and the cost-aware statistical hedge is one-step.

Estimate the risk and cost of hedging an existing short index put with SPY. The primary comparison is the cost-aware statistical hedge versus the daily textbook hedge. Daily statistical hedging isolates the effect of the volatility correction. An unhedged position provides scale.

## Sample and clock

Use the two pinned HistoricalData.net 2022H2 archives. July and August supply initial estimation history. Start test entries on September 1. Use consecutive six-session episodes (entry close plus five close-to-close intervals), one contract per episode, without overlapping positions. Select on the preceding close from European AM-settled SPX puts with 30–60 calendar days remaining and positive two-sided quotes, displayed size on both sides, valid IV and Greeks. Choose maturity nearest 45 days, then strike nearest spot, breaking ties by earlier expiry and lower strike. Stop on missing held marks rather than retrospectively replacing a contract.

Signals observed at close t execute at the following session's close. The option is sold at the entry bid and repurchased at the exit ask. Intermediate valuation uses the midpoint. Both option fills and raw SPY closes are simulation assumptions. There are no quote-update timestamps. The SPY hedge earns or owes cash distributions on shares held overnight. Use the raw close for share trades. Ignore financing, stock borrow, commissions and margin. Always close the remaining hedge on exit.

## Policies

1. Vendor European option delta times 100 and the SPX/SPY level ratio approximates the hedge in shares. For a short put, the hedge is typically short SPY.
2. Estimate the sensitivity of implied volatility to index returns. Each day match yesterday's eligible near-the-money puts (within 3% of spot) to today's marks on the same contracts, take the median IV change, then regress the last 40 daily changes on simple index returns with an intercept. Require at least 20 complete days. Each date contributes one observation. Add 100 times vega times the fitted slope divided by SPY to the baseline share target. Vega is per unit of decimal volatility. Round the total to whole shares.
3. With the statistical target h*, previous position h0 and candidate h, minimize (lambda/2) Var(change in SPY) (h-h*)² + c |h-h0|. Use the most recent 40 SPY daily total dollar changes and marginal trading cost c equal to 1 basis point of signal-day SPY. Set lambda = 0.0001 per dollar. Project h0 onto the no-trade interval around h* of half-width c/(lambda Var), then select the better adjacent integer by objective value. Charge all SPY trades, including entry and exit, on executed dollar notional.

## Evaluation

Report sample standard deviation of daily gross hedged P&L in dollars (daily hedging error), net P&L, worst net day, shares and dollars traded, and separate SPY and option costs. Allocate entry costs to the first daily interval. Pair policies on identical intervals. Show a 95% paired percentile interval for the difference in daily error using 5,000 resamples of whole five-day episodes (seed 2022). Sensitivities vary one-way SPY costs across 0.5, 1 and 2 bp and risk aversion across 0.000025, 0.00005, 0.0001, 0.0002 and 0.0004 per dollar. Keep the primary specification regardless of rank. Analyze the worst primary-policy day. This is a short historical pilot on dates previously used for a different pricing study.
