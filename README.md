# Hedging an option position when you know the exit date

[![tests](https://github.com/mushfiqmahim/exit-aware-hedging/actions/workflows/tests.yml/badge.svg)](https://github.com/mushfiqmahim/exit-aware-hedging/actions/workflows/tests.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A desk is short an option, hedges it with SPY shares, pays a fee on every share traded and must unwind on a known date. This project solves the daily share decision exactly under a two-point forecast of target moves (an integer dynamic program with a closed-form final-night rule) and backtests it on 304 short SPY put positions across nine years, 2010–2023.

## Result

The comparison named in advance, five-night against one-step (a cost-aware rule looking one night ahead), was not significant: five-night scored lower in 5 of 9 years, by \$0.050 per held interval on average (paired t = −1.74, 8 df, p = 0.12). In the four losing years (2012–2014 and 2016) one-step traded 0 to 138 shares all year and the unhedged put scored at least as well as every hedge, so those years mostly ask whether hedging one contract was worth a 1 bp fee.

The other comparisons were added after scoring. The three with p below 0.01 stay below 0.05 after Holm's adjustment across every comparator tested ([all tests](docs/PANEL.md)).

| Five-night compared with | Comparator's mean score | Years five-night lower | Five-night minus comparator | t (8 df) | p, unadjusted |
|---|---:|---:|---:|---:|---:|
| One-step (pre-specified) | \$0.520 | 5 of 9 | −\$0.050 | −1.74 | 0.12 |
| Daily delta | \$0.571 | 8 of 9 | −\$0.101 | −4.32 | 0.003 |
| Full statistical target every day | \$0.604 | 9 of 9 | −\$0.134 | −5.28 | 0.0007 |
| Full statistical target on entry, then one-step | \$0.558 | 9 of 9 | −\$0.088 | −4.69 | 0.002 |
| Five-night's opening hedge, then one-step | \$0.482 | 6 of 9 | −\$0.012 | −2.12 | 0.07 |

Five-night's mean score was \$0.470; the unhedged put's \$1.080. One-step alone did not beat daily delta reliably (−\$0.051, p = 0.23), so the horizon-aware opening is what makes the difference. Opening at the full target lost every year: the size of the opening hedge matters.

![Five-night minus daily delta and minus one-step, by year: change in SPY fees, change in risk penalty, net score change](results/spy-panel/tradeoff.png)

Against daily delta, five-night pays far less in fees for a little more risk; against one-step it holds a larger hedge, buying lower volatility with higher fees.

**Terms**
- **Position:** one short SPY put held five nights, then closed with its hedge; each night is a *held interval* (1,520 in total).
- **Five-night:** plans each trade over all nights left to the exit.
- **One-step:** trades only when one night's risk reduction outweighs today's fee.
- **Daily delta:** trades every day to the vendor's option delta.
- **Full statistical target:** delta plus a volatility-response term (Hull and White, 2017); both optimizers aim at it.
- **Score:** SPY fees (including entry and exit) per held interval plus λ/2 × variance of daily hedged P&L; λ = 0.0001 per dollar, 1 bp one-way fee, lower is better, each year weighted equally. Option spreads are common to all policies and left out.

**Mechanism.** Giving one-step five-night's opening hedge leaves only −\$0.012 of the −\$0.050 gap. Starting flat against a fixed target for T nights with one forced unwind, the best opening stops 2c/(Ta) short of the target (c: fee per share; a: λ × variance of a share's daily dollar change). One-step stops c/a short, weighing only the entry fee against one night, which matches T = 2. At T = 5 the gap is 0.4 c/a, so five-night opens larger; expected target moves pull it back toward one-step. [Derivation](docs/METHOD.md)

**Size.** The differences are small in dollars: about \$17 per contract-year against daily delta and \$8 against one-step, beside \$122–\$455 of option spread ([by year](results/spy-panel/annual-dollars.csv)). Risk scales with the square of size and fees linearly, so stakes grow with the book. The 1 bp fee also exceeds the closing SPY half-spreads measured here, 0.11–0.59 bp ([quotes](docs/EXECUTION.md#lean-spy-quote-bars)).

**Scope.** One contract per position at one fixed λ, traded at the close plus a modeled fee. Rules written before scoring excluded 2018–2020 and 2025 (incomplete calendars); 2017 and 2021 were dropped under the missing-mark rule; 2024 was the separate design study. Restoring the usable 2017 and 2021 positions gives 10 of 11 years against daily delta. Scaling λ to each year's SPY price, a post-hoc check, gives 9 of 9 against one-step and 7 of 9 against daily delta ([sensitivities](docs/PANEL.md#sensitivity-scaling-risk-aversion-to-spys-price)).

**When is the exit known?** Whenever a book must be flat by a set date: a scheduled expiry or roll, a book transfer, a risk-limit reset.

**Related work.** No-trade hedging bands under proportional costs go back to Leland (1985), Hodges and Neuberger (1989), Whalley and Wilmott (1997) and Zakamouline (2006). Liu and Loewenstein (2002) show a finite horizon reshaping the no-trade region as it approaches, the continuous-time analogue of a known exit.

**Whalley–Wilmott benchmark** (added after scoring). Five-night scored lower than a [Whalley–Wilmott band](docs/PANEL.md#whalleywilmott-benchmark-added-after-scoring) around the same target in 6 of 9 years (mean −\$0.018 per held interval; t = −1.19, p = 0.27, not significant). The band ignores the known exit, and in 2013 it scored worse than leaving the put unhedged.

**History.** The experiments ran on RunPod and were committed here together on 2026-12-09, so git history cannot date the protocols; "written before scoring" rests on the author's record.

## More results

- [Nine-year panel](docs/PANEL.md) · [Method and proofs](docs/METHOD.md) · [2024 SPY study and fees](docs/SPY2024.md)
- [SPX studies](docs/SPX.md) (August 2019 pilot: daily delta scored best) · [2022 design](docs/PROTOCOL.md)
- [Execution checks](docs/EXECUTION.md) · [Designs](docs/EXECUTION_DESIGNS.md) · [Data sources](docs/DATA_SOURCES.md) · [Module map](hedgelab/__init__.py)

## Reproduce

Python 3.12. Tests run offline; downloads are checksum-verified.

```bash
python -m pip install -e ".[research]"
python -m unittest discover -s tests
python tools/across_year_tests.py         # rebuilds the Result table from committed CSVs
python -m hedgelab.multiyear --download   # full nine-year rerun, about 0.5 GB
```

Raw data (`data/`) and ledgers (`work/`) are git-ignored.

## License

Code: [MIT](LICENSE). Market data and data-derived outputs remain under each provider's terms; see [Data sources](docs/DATA_SOURCES.md).
