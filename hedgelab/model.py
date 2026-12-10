"""Estimate the spot/volatility relationship and compute integer share targets."""
import math
from statistics import NormalDist

import numpy as np
import pandas as pd

CONTRACT_MULTIPLIER = 100  # units of the underlying per option contract
MIN_DTE, MAX_DTE = 30, 60  # calendar days to expiry of the eligible put pool
TARGET_DTE = 45  # preferred maturity when selecting the put
NEAR_MONEY = 0.03  # max |strike / spot - 1| for matching implied-volatility changes
SIGNAL_WINDOW = 40  # rolling sessions for the volatility beta and SPY variance
MIN_SIGNAL_OBS = 20  # observations required before a signal is reported


def eligible(chain):
    """Valid quotes with 30 to 60 days to expiry, the pool from which puts are chosen."""
    return chain.loc[chain.valid & chain.dte.between(MIN_DTE, MAX_DTE)]


def select_put(chain):
    """Contract id closest to 45 days to expiry, then closest to the money."""
    pool = eligible(chain).assign(maturity_distance=lambda f: (f.dte - TARGET_DTE).abs())
    if pool.empty:
        raise ValueError("No eligible contract at the decision close")
    return pool.sort_values(["maturity_distance", "distance", "dte", "strike"]).index[0]


def estimate_signals(spy, chains):
    """Daily SPX close, median matched IV change, and rolling 40-session signals.

    ``beta`` regresses the IV change on the SPX return; ``variance`` is the
    rolling variance of the dividend-adjusted SPY price change. Both need at
    least 20 observations and are NaN before that.
    """
    observations = []
    prior = None
    for date, chain in chains.items():
        spot = chain.underlying_close.iloc[0]
        iv_change = np.nan
        if prior is not None:
            pool = eligible(prior)
            pool = pool.loc[pool.distance <= NEAR_MONEY]
            current_iv = chain.loc[chain.valid, "iv"].reindex(pool.index)
            matched = (current_iv - pool.iv).dropna()
            if not matched.empty:
                iv_change = matched.median()
        observations.append((date, spot, iv_change))
        prior = chain
    daily = pd.DataFrame(observations, columns=["date", "spx", "iv_change"]).set_index("date")
    returns = daily.spx.pct_change()
    good_returns = returns.where(daily.iv_change.notna())
    window = good_returns.rolling(SIGNAL_WINDOW, min_periods=MIN_SIGNAL_OBS)
    daily["beta"] = window.cov(daily.iv_change) / window.var()
    price_change = spy.close.diff() + spy.dividend
    daily["variance"] = price_change.rolling(SIGNAL_WINDOW, min_periods=MIN_SIGNAL_OBS).var()
    return daily


def delta_shares(put, spy_price):
    """SPY shares matching one contract's SPX delta (negative for a put)."""
    return CONTRACT_MULTIPLIER * put.delta * put.underlying_close / spy_price


def share_targets(put, spy_price, beta):
    """Return ``(delta_target, statistical_target)``; the latter adds vega times ``beta``."""
    base = delta_shares(put, spy_price)
    return base, base + CONTRACT_MULTIPLIER * put.vega * beta / spy_price


def cost_aware(target, previous, variance, cost, risk_aversion):
    """Solve the one-step quadratic risk plus linear turnover problem in shares."""
    curvature = variance * risk_aversion
    if not all(map(math.isfinite, [target, previous, curvature, cost])) or curvature <= 0 or cost < 0:
        raise ValueError("Expected finite target, positive risk scale and nonnegative cost")
    width = cost / curvature
    optimum = min(max(previous, target - width), target + width)

    def objective(shares):
        return 0.5 * curvature * (shares - target) ** 2 + cost * abs(shares - previous)

    return min([math.floor(optimum), math.ceil(optimum)], key=objective)


def gamma_shares(put, spy_price):
    """Black-Scholes gamma of one short-put contract in SPY shares per $1 SPY move.

    d1 is recovered from the vendor put delta (N(d1) - 1), so no rate or dividend
    input is needed; the SPX/SPY level ratio converts index gamma to SPY units.
    """
    tau = put.dte / 365
    d1 = NormalDist().inv_cdf(min(max(1 + put.delta, 1e-9), 1 - 1e-9))
    gamma = math.exp(-d1 * d1 / 2) / math.sqrt(2 * math.pi) / (put.underlying_close * put.iv * math.sqrt(tau))
    return 100 * gamma * (put.underlying_close / spy_price) ** 2
