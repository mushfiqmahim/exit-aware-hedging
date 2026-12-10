"""Signal-day decisions, next-close execution and self-financing P&L."""
import numpy as np
import pandas as pd

from .model import CONTRACT_MULTIPLIER, cost_aware, delta_shares, select_put, share_targets

POLICIES = ("unhedged", "delta", "statistical", "cost-aware")
EPISODE_CLOSES = 6  # entry close, four rebalancing closes, unwind close
LAST_STEP = EPISODE_CLOSES - 1  # offset of the unwind close within an episode
BASIS_POINTS = 10_000  # basis points per unit; divide a bps fee by this
BOOTSTRAP_DRAWS = 5000
BOOTSTRAP_SEED = 2022


def simulate(spy, chains, signals, policy, bps=1.0, risk_aversion=0.0001, *,
             first_entry="2022-09-01", share_rule=None, entry_dates=None):
    """Simulate six-close short-put episodes hedged with SPY under ``policy``.

    Each episode sells the put chosen at the prior close, rebalances on five
    closes using signals from the previous close, and unwinds on the sixth.
    ``bps`` is the one-way SPY fee and ``risk_aversion`` feeds the cost-aware
    rule. An optional ``share_rule`` replaces that rule; it receives the
    signal-close inputs and the nights held after its fill. ``entry_dates``
    restricts the run to a subset of the regular entry schedule. Returns one
    ledger row per episode and close.
    """
    records = []
    calendar = spy.index
    first_entry = calendar.get_loc(pd.Timestamp(first_entry))
    if first_entry < 1 or first_entry + LAST_STEP >= len(calendar):
        raise ValueError("Need a preceding signal date and six test-session closes")
    starts = range(first_entry, len(calendar) - LAST_STEP, EPISODE_CLOSES)
    if entry_dates is not None:
        selected = pd.DatetimeIndex(entry_dates)
        planned = calendar[list(starts)]
        if selected.empty or selected.has_duplicates or not selected.isin(planned).all():
            raise ValueError("Selected entries must be a nonempty subset of the original schedule")
        starts = [i for i in starts if calendar[i] in selected]
    for start in starts:
        selection = calendar[start - 1]
        contract = select_put(chains[selection])
        shares = 0
        for offset in range(EPISODE_CLOSES):
            idx = start + offset
            date, decision = calendar[idx], calendar[idx - 1]
            mark = chains[date].loc[contract]
            last = chains[decision].loc[contract]
            close, last_close = spy.at[date, "close"], spy.at[decision, "close"]
            beta = signals.at[decision, "beta"] if "beta" in signals else np.nan
            if policy == "unhedged" or offset == LAST_STEP:
                new_shares = 0
                target = 0.0
            else:
                if policy == "delta":
                    target = delta_shares(last, last_close)
                else:
                    _, target = share_targets(last, last_close, beta)
                if not last.valid or not np.isfinite(target):
                    raise ValueError(f"Missing decision input on {decision} for {contract}")
                if share_rule is not None:
                    new_shares = share_rule(
                        target, shares, signals.at[decision, "variance"],
                        last_close * bps / BASIS_POINTS, risk_aversion, LAST_STEP - offset, decision
                    )
                elif policy == "cost-aware":
                    new_shares = cost_aware(target, shares, signals.at[decision, "variance"],
                                            last_close * bps / BASIS_POINTS, risk_aversion)
                elif policy in ("statistical", "delta"):
                    new_shares = round(target)
                else:
                    raise ValueError(f"Unknown policy {policy}")
            traded = new_shares - shares
            option_pnl = 0 if offset == 0 else -CONTRACT_MULTIPLIER * (mark.mid - last.mid)
            hedge_pnl = shares * (close - last_close + spy.at[date, "dividend"])
            option_cost, option_fill = 0.0, np.nan
            if offset == 0:  # sell the put at the bid
                option_cost, option_fill = CONTRACT_MULTIPLIER * (mark.mid - mark.bid), mark.bid
            if offset == LAST_STEP:  # buy it back at the ask
                option_cost, option_fill = CONTRACT_MULTIPLIER * (mark.ask - mark.mid), mark.ask
            notional = abs(traded) * close
            spy_cost = notional * bps / BASIS_POINTS
            records.append(dict(policy=policy, episode=calendar[start], date=date,
                                decision=decision, contract=contract, step=offset,
                                shares_before=shares, target=target, shares_after=new_shares,
                                trade=traded, spy_fill=close if traded else np.nan,
                                option_fill=option_fill,
                                beta=beta, notional=notional,
                                option_pnl=option_pnl, hedge_pnl=hedge_pnl,
                                gross=option_pnl + hedge_pnl, spy_cost=spy_cost,
                                option_cost=option_cost,
                                net=option_pnl + hedge_pnl - spy_cost - option_cost))
            shares = new_shares
    return pd.DataFrame(records)


def intervals(ledger):
    """Carry the entry close's costs into the first earned daily P&L interval."""
    pnl = ledger.loc[ledger.step > 0].copy()
    entries = ledger.loc[ledger.step == 0].set_index("episode")
    first = pnl.step == 1
    for column in ("spy_cost", "option_cost", "net"):
        pnl.loc[first, column] += pnl.loc[first, "episode"].map(entries[column])
    return pnl


def summarize(ledger):
    """Headline risk, cost and turnover statistics for one policy ledger."""
    pnl = intervals(ledger)
    return dict(episodes=ledger.episode.nunique(), intervals=len(pnl),
                daily_error=pnl.gross.std(), worst_net_day=pnl.net.min(),
                net_pnl=pnl.net.sum(), shares_traded=ledger.trade.abs().sum(),
                turnover_usd=ledger.notional.sum(), spy_cost=ledger.spy_cost.sum(),
                option_cost=ledger.option_cost.sum())


def paired_interval(candidate, baseline):
    """95% paired-bootstrap interval for the difference in daily error, by episode."""
    def matrix(ledger):
        return intervals(ledger).pivot(index="episode", columns="step", values="gross")
    left, right = matrix(candidate), matrix(baseline)
    if not left.index.equals(right.index) or not left.columns.equals(right.columns):
        raise ValueError("Hedges must use identical intervals")
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    ids = rng.integers(len(left), size=(BOOTSTRAP_DRAWS, len(left)))
    def errors(frame):
        return frame.to_numpy()[ids].reshape(len(ids), -1).std(axis=1, ddof=1)
    return np.quantile(errors(left) - errors(right), [0.025, 0.975])
