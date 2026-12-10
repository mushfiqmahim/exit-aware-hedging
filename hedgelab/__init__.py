"""Cost-aware hedging of a short option with SPY shares when the exit date is known.

Module map
----------
Core library (no network access, no command line):

- ``horizon``  -- integer-share dynamic program with a known exit date.
- ``model``    -- spot/volatility signal estimation, put selection, share targets.
- ``backtest`` -- signal-day decisions, next-close execution, self-financing P&L.
- ``data``     -- the pinned 2022H2 archives, plus the shared ``fetch_verified``,
  ``verify`` and ``unique_index`` helpers used by every data reader.

Data readers (download only with ``--download``; always check a pinned SHA-256):
``etf_replication`` (2024 SPY options), ``spx_august_source`` (August 2019 SPX),
``spx_snapshot`` (Cboe 2023-08-25 sample), ``spy_quotes`` (LEAN quote bars),
``nyse_venue`` (NYSE National BBO), ``theta_sample`` (ThetaData tick sample).

Studies, each runnable as ``python -m hedgelab.<module>``:

- Headline results: ``multiyear`` (nine-year SPY panel), ``horizon_study``
  (2022 SPX), ``etf_replication`` (2024 SPY), ``august_study`` (2019 SPX pilot).
- Benchmarks and sensitivities: ``benchmarks``, ``unhedged``, ``scale_check``,
  ``price_scale``, ``available_cases``, ``skew_check``, ``scenarios``,
  ``inference_audit``.
- Fees: ``fee_replay``, ``fee_planning``.
- Execution and quote audits: ``execution_audit``, ``quote_match``,
  ``quote_request``, ``paired_quotes``, ``timing_replay``,
  ``paired_timing_bounds``, ``timing_frontier``, ``public_tick_study``,
  ``theta_identity``.
- Figures only: ``panel_figure``, ``fee_figure``.
- Publishing: ``publish`` (reduces local outputs to the committed ``results/``).

``python -m hedgelab`` runs the original 2022 one-step baseline
(``docs/SPX.md``). Studies write detailed output under ``work/``.
"""
