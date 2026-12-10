# Execution designs and data request

This appendix to [EXECUTION](EXECUTION.md) keeps the designs for the execution checks, each written before its results were scored (see the README's History note), and the data request for the paired 2022 replay. The design texts are reproduced as written; only names and links were updated.

## Dated quote replay

Written before scoring. Results: [EXECUTION › Dated quote replays](EXECUTION.md#3-dated-quote-replays).

Selected by quote availability, before reading any policy outcomes for these dates. Attempt all six consecutive QuantConnect LEAN SPY minute quote sessions on October 4 and October 7–11, 2013. If the input qualifies, open a separately scheduled five-night SPY monthly put on October 4 using the October 3 decision and original eligibility. Fix the projected orders for all six dates before examining quote-based cash P&L. Do not overwrite the original panel's schedule or count this as an independent SPX test. The replay uses dates inside the already studied 2013 market regime.

Compare daily delta and five-night planning. Use pre-close SPY reference quotes, preserve original bid-entry/ask-exit options cash flows and share dividends, and check displayed volume in shares before treating a side price as a displayed one-lot-or-larger price. Show timing relative to the reference close separately from the spread paid to cross. A minute bar records side observations within its minute and may lack tick-level synchrony. Disclose missing venue/source guarantees and changes in the option-versus-hedge clock. Classify test fixtures or unknown market provenance explicitly. Do not present a hypothetical spread fill as an achieved price.

Separately match available 2023 samples to the existing March-start ETF schedule by date. Inspect all matching dates including sessions with no trade. Distinguish national NBBO snapshots from single-venue quotes and side-by-side minute bars. No combining different venues or days into a single synthetic NBBO.

## Paired pre-close SPX and SPY quotes (2022)

Written before scoring. The primary replay has not been run for lack of data; the secondary price sensitivity is reported in [EXECUTION › Common-price bounds](EXECUTION.md#common-price-bounds-and-the-closing-window).

### Primary question

Can previously selected 2022 SPX puts and their fixed integer SPY hedges be repriced against a fresh, sufficiently large quote on both legs across a full five-night position? Start with all 14 original September–December 2022 positions. Use the original dated share orders and contract identifiers; do not reselect a position or adjust an order to fit available data. The primary comparisons are five-night versus daily delta and one-step. A newly available period or alternate clock is an explicitly labeled extension. Keep the dates considered and reasons for exclusion.

Use the XNYS scheduled close minus one minute on all six book sessions, including early closes. For each instrument, use only quote state observable at or before that instant, within the same session. The primary screen requires valid two-sided markets, latest bid and ask updates at most 1,000 ms old and at most 100 ms between the earliest and latest of all four side updates. Reject invalidated, crossed, nonpositive, missing or ambiguous states; locked valid markets are permitted. Require positive displayed size on both sides and sufficient displayed capacity on the traded side for each policy, one option contract or the full integer-share order. Keep quote evidence on holds for common-clock marks. Simulated policies are alternative books and do not compete for displayed size. Distinguish national consolidated feeds and venue-only observations; require documented market coverage, event availability and side timestamps. Minute bars and trade prices cannot pass as side-update events.

The short option sells at the bid and buys back at the ask. Buy SPY at its offer and sell at its bid. Use option multiplier 100, actual carried-share dividends, a flat terminal inventory check and a direct premium-plus-trades cash reconciliation. Spread crossing replaces the modeled one-basis-point fee. The test reports conditional quote-reference cost and P&L. Queue priority, routed fill probability, impact and additional fees remain unobserved. Suppress any incomplete episode's score, preserve the rejected sessions and require the same eligible episodes for paired comparisons.

### Secondary price sensitivity if quote coverage is limited

Keep the same prior-close hedge orders and option cash flows. On each SPX book date take the low and high of the SPY trades across the last 1, 5 or 15 complete minutes of the actual regular session. Allow one common SPY reference price per day anywhere in that interval for both strategies. Charge 1 bp on each policy's own absolute trade at that reference. Compute the exact minimum and maximum five-night minus daily delta or one-step net P&L over all such price paths, for the whole sample and by episode. Compare with the looser calculation allowing each strategy an independent price. The original daily close is a baseline and may lie outside the last-minute trade range. The result is a conditional bound under a common trade-price reference. It does not bound spreads, market impact or attainable quote fills.

## Closing-window break-even (exploratory)

Written after the fixed-window result and before the window search was scored. Results: [EXECUTION › Common-price bounds and the closing window](EXECUTION.md#common-price-bounds-and-the-closing-window).

After the fixed 1, 5 and 15 minute sensitivity was scored, both aggregate lower bounds remained positive. This exploratory follow-up asks when that guarantee first disappears under the same common-price model. Keep all 14 SPX episodes, all 84 order dates, the signed share orders, option cash flows and proportional fee fixed. Use a single common SPY price per date anywhere between the lowest and highest recorded regular-session trades in the trailing window.

Evaluate every integer window from one minute to the duration of the shortest regular session in the panel (210 minutes). For each comparator report the first window for which the exact lower bound of five-night minus comparator cash P&L is at or below zero, the preceding window and the complete curve. If no such window occurs, report that the tested range ends at 210 minutes. Check nestedness and verify the 1, 5 and 15 minute results independently against the fixed-window run. These are conditional historical cash P&L differences, with no predictive or execution guarantee. A window measured in minutes is the set of reference prices allowed by a sensitivity calculation. It is not an estimate of signal, network or order latency.

## August 19, 2025 public tick sample

Written before measurement. Results: [EXECUTION › 2025 tick sample](EXECUTION.md#4-2025-tick-sample).

This separate, availability-selected one-day experiment was specified before calculating results. It measures how often a historical two-leg quote reference can be constructed at a clock fixed in advance. It does not add a five-night episode to the 2022 test.

Use the standard SPX September 19, 2025 put whose strike is nearest to the previous index close (6,449.15 on August 18; break ties toward the lower strike) among contracts supplied in the real sample. Exclude SPXW. Verify the ETF identity, quote universe, stock size units and vendor time semantics from the source documentation. Record any unresolved provenance; numerical agreement with the publicly observed SPY close is a cross-check and does not independently identify an unlabeled stock file. In that case label the stock leg as unconfirmed and keep it out of a verified paired SPX/SPY count.

Attempt every whole-minute clock from 09:31 through 15:59 ET inclusive (389 clocks). Report 15:59 separately. At each clock read backward in each source using the last available report strictly before the cutoff. Flag ambiguous order or states at the timestamp boundary. Preserve nonpositive, withdrawn or ineligible last states as failures. Check a hypothetical simultaneous sale of one put contract and 500 shares; the stock quantity is a standardized capacity test, not a delta estimate or a strategy order. Report number of valid states, size-qualified states, freshness and synchronization filters and midpoint-to-bid crossing costs in dollars. Keep counts sequential or identify overlapping reasons.

If records time-stamp the full BBO message only, separate message age from time since the latest independently visible price/size/venue/condition change on each side. Track a side's history only after its state is observed; do not impute a fresh time to an unchanged opposite side. Prefer same-source, documented trading eligibility conditions. Report message-based and visible-change diagnostics explicitly, with 1,000 ms age and 100 ms cross-side skew thresholds for comparison. Neither surrogate certifies unobservable side update times, nor does a clock observation establish a fill. If exact side updates, identity or condition semantics are unavailable, give the strongest qualified result and retain the failed strict screen.

[Prior session index close](https://fred.stlouisfed.org/data/SP500) · [Primary protocol](#paired-pre-close-spx-and-spy-quotes-2022)

## Data request for the 14 SPX positions

**Status.** The checked public samples do not establish a complete 2022 episode under the [paired-quote protocol](#paired-pre-close-spx-and-spy-quotes-2022). The missing evidence is the history of **four independently dated sides** at the chosen clock, including the displayed size and validity of each side. A common date, a minute-bar end, an underlying's last trade or an option-chain snapshot cannot identify those four update times.

Give the [84-session request CSV](../results/quote-request.csv) to a data holder entitled to provide a national two-sided quote-state extract. Each row identifies one trading date, one selected AM-settled SPX put, and the SPY ETF: 168 instrument-session pairs from September 1 through December 30, 2022. The request can be filled in part; the replay reports which complete positions qualify. The CSV SHA-256 is `2278abcc78a84d674bf8b2026e9dce55d4db1bec863f82ba9842819c516657ca`. It contains contract keys, share sizes and times, and no prices. Rebuild it with `python -m hedgelab.quote_request --output work/quote-request.csv` after generating the original and horizon ledgers; the command verifies the recorded order and option-fill digests first.

### What to extract

For each row, reconstruct the national quote for both symbols **as of the UTC cutoff**, using a documented initial state and all subsequent updates and invalidations through that instant. The `session_open_utc` and inclusive `cutoff_utc` delimit the regular-session reconstruction. The protocol requires side-specific update times, sides at most 1,000 ms old, and a four-side timestamp span of at most 100 ms. An export limited to the final second can omit information needed to reconstruct a standing or invalidated side. Preserve source documentation, sequence order and side sizes.

- `option_compact` is the normalized SPX option key expected by the replay. `option_osi` is its fixed-width, 21-character version, with the SPX root right-padded to six characters. `equity_symbol` is SPY in every row.
- `selected_on` is the prior-close session that fixed the contract for the entire position. `signal_on` is the previous exchange session for the order on this particular date. Those dates explain how the request was generated; only the dates in `session` are quote requests.
- `option_order_contracts` is −1 at entry, 0 on intermediate marks, and +1 on the final buyback. `max_spy_sell_shares` and `max_spy_buy_shares` give the largest order on each side across the four alternative policies. A common date needs the larger individual size instead of the sum of counterfactual orders. Export every requested date, including holds and insufficient-size observations, so exclusions remain auditable.
- Use the session's own cutoff. November 4 and November 7 have cutoffs of 19:59 UTC and 20:59 UTC respectively as New York transitions to standard time. The November 25 early close has a cutoff of 17:59 UTC (12:59 New York).

### Smallest first request

Start with the first episode. The August 31, 2022 signal selected one **standard AM-settled SPX October 21, 2022 3955 put**, compact OCC identifier `SPX221021P03955000`. Its hedge is the **SPY ETF**, in shares. Request historical top-of-book quote **events** for both instruments on September **1, 2, 6, 7, 8 and 9**, 2022. The study ledger already contains the selected contract and daily orders; no new option universe or trade history is needed to reprice those orders.

All six September cutoffs are **15:59:00 New York / 19:59:00 UTC**. Request each session separately, with a valid initial state plus all subsequent updates, corrections, invalidations and available sequence information through the cutoff. Starting at 09:30 ET is a practical first request; verify the state of both sides or extend the same-session lead-in where necessary. Preserve source order and timestamps. A single snapshot at the cutoff cannot seed a fresh side. For the other 13 episodes derive each cutoff from the XNYS calendar. For example, November 25, 2022 closes at 13:00 ET, giving **12:59 ET / 17:59 UTC**. [Selection and clock](#paired-pre-close-spx-and-spy-quotes-2022) · [NYSE 2022 calendar](https://s2.q4cdn.com/154085107/files/doc_news/NYSE-Group-Announces-2022-2023-and-2024-Holiday-and-Early-Closings-Calendar-2021.pdf)

### Which source supports which fields?

| Route | Fields and coverage | Qualification |
|---|---|---|
| **ThetaData historical tick quotes** | For each date request option history with `interval=tick`, symbol SPX, expiration 20221021, strike 3955, right put. Request stock history for SPY with `interval=tick` and explicit `venue=utp_cta`. The option product describes OPRA NBBO and the stock product describes UTP/CTA NBBO. Both schemas include millisecond timestamp, bid/ask, per-side exchange, condition and size. | The stock endpoint also offers Nasdaq Basic, which has different coverage. Tick records report a common message timestamp. Confirm its historical clock semantics, size units, ordering at equal timestamps, and status coverage before deriving four side clocks. Each intraday date needs a separate tick request. Authenticated Theta Terminal and entitlement are required. The Options Standard tier was listed at \$80/month with 10 years of tick history (as listed by ThetaData in 2025). Stock entitlement and applicable license fees are separate. [Option schema](https://www.thetadata.net/docs/operations/option_history_quote.html) · [Stock schema](https://thetadata.net/docs/operations_python/stock_history_quote.html) · [Provider pricing](https://www.thetadata.net/pricing) |
| **NYSE Daily TAQ, SPY leg** | The SIP publication time, participant ID, sequence, best prices, sizes, conditions and administrative files support national quote-state reconstruction. Obtain the Daily Quotes **and** National BBO files. For CTA securities like SPY, records with national BBO indicator G in Daily Quotes can set both sides and be absent from the NBBO supplement. | Validate the contract-year specification and convert 2022 round-lot units to shares. A portfolio of single-exchange BBO feeds would be a separate reconstruction with its own missing-venue and eligibility risks. The lab's NYSE National sample is one venue. Institutional access or a licensed extract is needed for the six dates; no subscribed institutional extract was located. [NYSE Daily TAQ](https://www.nyse.com/data-products/catalog/daily-taq/) · [Client specification, sections 4–5](https://www.nyse.com/publicdocs/nyse/data/Daily_TAQ_Client_Spec_v3.3a.pdf) |
| **Cboe MDR, alternative SPX leg** | Cboe lists historical SPX quote updates, sizes, market condition, contract fields and exchange record time. For the 2022 period the product documents Eastern time to milliseconds and an OPRA-generated sequence number. | This is Cboe's exchange-captured MDR product. Establish the message clock, venue scope, historical contract coverage and mapping to the intended quote reference with the provider. An OPRA sequence field alone does not establish national SIP publication time. DataShop offers a date-range order via SFTP. [Product and fields](https://datashop.cboe.com/mdr-quotes-trades-data) |
| **Databento OPRA** | Consolidated quote-update schema CMBP-1 starts March 28, 2023. September 2022 can have CBBO-1m observations. | The older minute schema cannot resolve the 1,000 ms age or 100 ms cross-leg requirement. A later CMBP-1 period would be a separately declared extension and would still need a national stock-quote source. [Schema-specific start dates](https://databento.com/blog/opra-improvements-coming-soon) |
| **QuantConnect and free samples** | QuantConnect Cloud offers free, account-based access to minute US index-option bars starting January 2012, and SIP-derived US equity data. Public LEAN SPX fixtures contain January 4 and 14, 2021 for the same January 15 expiry. Cboe's August 25, 2023 sample supplies one shared 15:45 snapshot. | These can support minute-bar or snapshot sensitivity checks. The two LEAN dates are nonconsecutive; the Cboe sample lacks SPY size. Neither minute bar ends nor displayed delayed tables establish per-side event ages. Cboe explicitly prohibits automated extraction of its delayed website quote tables. [QuantConnect dataset](https://www.quantconnect.com/data/algoseek-us-index-options) · [LEAN SPX fixture directory](https://github.com/QuantConnect/Lean/tree/58c3d0e53eae4e39b51afab36c58bba6a5fdd680/Data/indexoption/usa/minute/spx) · [Cboe dashboard policy](https://www.cboe.com/data/quotes/options/dashboard/) · [Cboe sample assessment](EXECUTION.md#cboe-1545-snapshot-august-25-2023) |

**Admission rule.** Map each raw record to its instrument, trading date, coverage and observable clock. Use independently supported side update times in the primary replay. A visible price, size, exchange or condition change provides evidence of activity on that side. When unchanged reassertions or an opposite-side update cannot be identified, the time since a visible change is a separate diagnostic. An untraceable side has unknown age. Resolve the publication/receipt basis and same-time ordering from the source, and retain invalidation records. Normalize size to **contracts** for SPX and **shares** for SPY. A quote with unverified observation time, units, state order or market coverage remains unscored. Apply the 1,000 ms side-age, 100 ms four-side span and policy-specific displayed-capacity screens to each of the six sessions. No paid feed or account was opened for this assessment.

### Replay input format

Put normalized CSVs and the provenance file under the ignored `data/` directory, and supply only quotes authorized for this use.

| CSV fields | Format and meaning |
|---|---|
| `symbol` | `SPY` or the dated compact SPX put identifier in the request |
| `event_ts`, `sequence` | When the full state was observable, with an explicit UTC offset and deterministic ordering for events sharing a timestamp |
| `bid_ts`, `ask_ts` | Independently supported times of the last bid and ask updates. Leave unknown times blank. |
| `bid`, `ask`, `bid_size`, `ask_size` | Full post-event state. Prices are dollars per share or index points; sizes are shares or contracts respectively. Preserve withdrawn or invalid sides as blank values or zeros. |
| `source` | Stable feed identifier matching that leg's reviewed provenance |

A normalized bid/ask row is a statement about the full state after that event. Retain invalidations. The replay selects the latest row available by its cutoff and then screens it. Replacing an invalid row with a previous quote would overstate usable liquidity.

For nonempty input pass a JSON document with the following structure, replacing each placeholder with the reviewed source details. The SHA-256 is for the normalized file bytes. The source description must establish national coverage, clock conventions and size units. The software checks fields and hashes; a user-supplied label alone cannot establish those properties.

```json
{
  "sha256": "<normalized CSV SHA-256>",
  "feeds": {
    "SPX": {"source": "<option feed>", "coverage": "national_nbbo", "documentation": "https://<provider>/<spec>", "normalization": "<contract ID, state reconstruction, feed time, size units, order and conditions>"},
    "SPY": {"source": "<equity feed>", "coverage": "national_nbbo", "documentation": "https://<provider>/<spec>", "normalization": "<symbol identity, state reconstruction, feed time, size units, order and conditions>"}
  }
}
```

The output directory contains session-by-policy diagnostics, per-episode cash and daily P&L, paired comparisons, and the run settings. Every alternative policy must cover all six sessions, including days when it holds its existing shares. For each comparison, the software uses the intersection of complete episodes. The score is half the study’s risk coefficient times the pooled sample variance of gross signed overnight P&L plus average SPY crossing expense per interval. Option spreads enter simulated net P&L. A direct cash account independently checks the signed midpoint changes, spread costs and dividends. All execution results are conditional on the displayed side and size still being available.

Run `python -m hedgelab.paired_quotes --quotes data/paired/events.csv --manifest data/paired/source.json --download` after generating the original ledgers. To reproduce the published absence-of-input check, supply a header-only CSV with the columns above and omit the manifest.
