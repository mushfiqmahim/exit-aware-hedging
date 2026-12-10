# Data sources

Raw market data is never committed. Each study downloads its inputs into `data/` (git-ignored), checks a pinned SHA-256, and writes detailed output to `work/` (also git-ignored). `results/` holds model outputs, aggregates and figures. Files that would let a reader rebuild a vendor's quotes are reduced by `python -m hedgelab.publish` before they are committed (see [What is published](#what-is-published)).

The terms column records only what this repository's own documents or links say. Where they say nothing, it reads "terms: see provider". Check each provider's current terms before reusing any data or output.

| Source | Used for | Link | Attribution | Terms |
|---|---|---|---|---|
| HistoricalData.net free samples: SPX options and SPY stock, July–December 2022 | Original 2022 SPX baseline, horizon study, timing replay and frontier, price bounds, quote request | [Samples page](https://historicaldata.net/samples.html) | "SPX option and SPY stock samples, July–December 2022: HistoricalData.net" | Terms: see provider. The stock ZIP contains the provider's format and data-use notes. |
| Philipp D. Dubach's options dataset (originally `philippdubach/options-dataset-hist`, offline since 2026), downloaded from the `anahatsingh-ui/options-dataset-hist` preservation mirror | Nine-year SPY panel (2010–2025 archives) and the separate 2024 study | [Pinned mirror tree](https://github.com/anahatsingh-ui/options-dataset-hist/tree/37f6c456fe1a4775c875673fb8ef907d5cd2fd66) · [Methodology PDF](https://github.com/anahatsingh-ui/options-dataset-hist/blob/37f6c456fe1a4775c875673fb8ef907d5cd2fd66/dataset_description.pdf) | "SPY option data: Philipp D. Dubach, via the options-dataset-hist mirror" | MIT, © 2025 Philipp D. Dubach, as stated by the mirror, which says it restored the original files byte-for-byte from a surviving fork's Git LFS storage. The original repository is offline, so the license could not be checked at its source. |
| Historical Option Data, Level 2 monthly sample, August 2019 | August 2019 SPX pilot | [Sample files](https://historicaloptiondata.com/sample-files/) (the provider's own Dropbox download link for the Level 2 August 2019 file) · [Format](https://historicaloptiondata.com/data-structure-level2/) | "SPX options, August 2019: Historical Option Data sample" | Terms: see provider. The samples page offers the files free, without registration, and states no license or redistribution terms. |
| Cboe DataShop option EOD summary sample (August 25, 2023) | 15:45 SPX and SPY spread snapshot; one dated SPY order check | [Sample ZIP](https://datashop.cboe.com/download/sample/217) · [Product page](https://datashop.cboe.com/option-eod-summary) | "Cboe DataShop sample data" | Terms: see provider. Cboe describes the files as demonstrations that may cover a subset of the market. The repository does not use Cboe's delayed quote dashboard, whose policy prohibits automated extraction. |
| QuantConnect LEAN repository sample data (SPY minute, second and tick quotes, October 2013 and August 3, 2023) | SPY closing spreads, tick ages, dated order replay | [Pinned sample](https://github.com/QuantConnect/Lean/tree/58c3d0e53eae4e39b51afab36c58bba6a5fdd680/Data/equity/usa) · [Field notes](https://github.com/QuantConnect/Lean/blob/58c3d0e53eae4e39b51afab36c58bba6a5fdd680/Data/equity/readme.md) | "SPY quote samples: QuantConnect LEAN repository (equity quotes attributed by LEAN to AlgoSeek)" | Terms: see provider. |
| NYSE historical data samples, TAQ NYSE National BBO (October 2–3, 2023) | Single-venue SPY closing quotes, dated order replay | [Sample directory](https://ftp.nyse.com/Historical%20Data%20Samples/TAQ%20NYSE%20NATIONAL%20BBO/) · [Specification](https://www.nyse.com/publicdocs/nyse/data/TAQ_Pillar_Products_Client_Spec_v2.3e.pdf) | "NYSE National BBO sample: NYSE" | Terms: see provider. |
| ThetaData public sample bundle (August 19, 2025) | 2025 tick-quote freshness study; stock identity check | [Sample description](https://thetadata.net/docs/Articles/Getting-Started/Sample-Data.html) · [Archive](https://thetadata.net/docs/sample_data.zip) | "Tick quote sample: ThetaData" | Terms: see provider. |

Cross-checks only (no data stored, single values quoted in the docs): Yahoo Finance hourly SPY bars and chartexchange daily SPY history ([ThetaData sample identity](#thetadata-sample-identity)), SPY dividends from [Tiingo](https://app.tiingo.com/spy/dividends), and the S&P 500 close from FRED. Terms: see provider.

## What is published

Everything in `results/` is a model output, a summary statistic or a figure, with these reductions:

| Committed file | What was removed or coarsened | Full version (local only) |
|---|---|---|
| `results/quote-match/dated-orders.csv` | Per-order timing, crossing and fee components, net cash changes, venue timestamps and quote ages. Model orders, quote clock and size flags remain. | `work/quote-match/dated-orders.csv` |
| `results/spy-tick-age-summary.csv` | Replaces the per-date tick file: no venue or condition codes, ages summarized across dates. | `work/spy-tick-age.csv` |
| `results/nyse-national-spy-profile.csv` | Quote age rounded to whole milliseconds; spread in whole cents; no basis-point spread. | `work/nyse-national-spy-profile.csv`, `work/nyse-national-spy.csv` |
| `results/spy-quote-profile.csv` | Spreads rounded to hundredths of a basis point. | `work/spy-quote-profile.csv` |
| `results/spx-snapshot.csv` | Dollar amounts rounded to cents, basis points to hundredths. | `work/spx-snapshot.csv` |
| `results/public-tick/close-minus-one.csv` | Spread and crossing-cost columns. Ages and screen flags remain. | `work/public-tick/close-minus-one.csv` |
| `results/horizon-example.csv` | All P&L and fee columns (final-interval gross P&L, two-trade fee, P&L after rebalance and exit), which together solve for quote differences. Policy decisions remain. | `work/horizon/horizon-example.csv` |
| `results/august2019/episodes.csv` | Per-episode option spread cost, which would give single quote spreads. The three-episode total stays in `summary.csv`. | `work/august2019/episodes.csv` |

The test fixtures in `tests/` use synthetic values, not vendor quotes.

## Provenance labels

Every number in the docs is either reproduced by a committed file in `results/` or labeled where it appears:

- **one-off check**: a check run once during development; no committed script or output reproduces it.
- **local ledger / checked locally**: computed from detailed output in `work/` that is not published, usually because it would expose vendor quotes.
- **checked by hand / source check**: a value read from a source file or website and compared by hand.

## ThetaData sample identity

ThetaData describes the bundle as one day of real market data: stock ticks are NBBO reported through the US equity SIPs and option ticks are OPRA NBBO. Each row has one millisecond New York timestamp and a bid and ask with size, exchange and condition (0 regular, 50 national BBO). There are no separate bid and ask update times. Option sizes are contracts; the stock size unit is not documented, and the CTA feed changed from round lots to shares only on November 3, 2025. [Stock fields](https://thetadata.net/docs/operations/stock_history_quote.html) · [Option fields](https://thetadata.net/docs/operations/option_history_quote.html) · [Quote conditions](https://http-docs.thetadata.us/Articles/Data-And-Requests/Values/Quote-Conditions.html) · [CTA round-lot FAQ](https://www.ctaplan.com/publicdocs/ctaplan/CTA_Round_Lot_Changes_FAQ.pdf)

The 3,771,994,492-byte ZIP is read by byte range. Its central directory and end record (bytes 3,771,968,622 to the end) have SHA-256 `b90c48d8cb137a51ef4cd059b17ca02a2ee70c936965ae001f5976520d577e8a`, and the two quote members have expanded SHA-256 `da66c6719da8b775a2e462d2fb3daf68811b878ef186b1b1d03b1ba6ff2b6175` (`td_sample/OPTION/SPX/quote_ticks/SPX_20250919_quotes_tick.csv`) and `19464661666b66222622b72b9a9fb1b6d5264986132a95d5579f857c56d0e85a` (`td_sample/STOCK/quote_tick.csv`). All three are pinned in `hedgelab/theta_sample.py`. The stock file omits its ticker, so **the SPY identification is inferred** from two checks:

1. Hourly bars from the stock trade file against Yahoo Finance SPY bars: of 28 open/high/low/close comparisons, 25 agree within \$0.0051, including all 20 in the five interior hours; the other three differ by \$0.13, \$0.0401 and \$0.02 (one-off check, by hand). [Dated hourly request](https://query1.finance.yahoo.com/v8/finance/chart/SPY?interval=1h&period1=1755561600&period2=1755648000) · [Daily SPY history](https://chartexchange.com/symbol/nyse-spy/historical/)
2. Put–call parity with the same vendor's labeled same-day SPY \$640 options: across 389 matched minutes the median absolute gap to the stock price was \$0.015 and the 95th percentile \$0.05. [Parity profile](../results/public-tick/spy-identity.csv)
