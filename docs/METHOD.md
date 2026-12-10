# Method: hedging with a scheduled exit

This page derives the share rules, shows when planning to the exit changes a trade, and records the design of the 2022 SPX horizon study that introduced them.

## Setup

A decision uses the observed target at a signal close. The order executes at the following session's close. One remaining night means the position earns one subsequent close-to-close hedge P&L before the scheduled unwind. That bookkeeping keeps the order independent of its own modeled fill price.

Let $p$ denote current SPY shares, $x$ the chosen integer position, and $t$ the observed target in shares. Let $a=\lambda v>0$, where $v$ is the estimated variance of the one-day change in one SPY share's dollar value and $\lambda$ is risk aversion per dollar. Let $c$ be the estimated dollar cost per share traded.

If $t$ is the variance-minimizing hedge, $t=-\operatorname{Cov}(\Delta V,\Delta S)/v$ with $\Delta V$ the option book's overnight P&L, then $\operatorname{Var}(\Delta V+x\Delta S)=v(x-t)^2+\text{const}$. So $\tfrac a2(x-t)^2$ is the mean–variance cost, in dollars, of the part of overnight risk that the SPY position controls. The constant (vega, gamma and basis risk) does not depend on $x$. The statistical target is this project's estimate of $t$.

## One night

The final decision minimizes

$$
L(x)=\frac a2(x-t)^2+c\lvert x-p\rvert+c\lvert x\rvert .
$$

For the interval $I=[\min(p,0),\max(p,0)]$, the two absolute values obey

$$
\lvert x-p\rvert+\lvert x\rvert=\lvert p\rvert+2\,\mathrm{dist}(x,I).
$$

For a point inside $I$, the route from $p$ through $x$ to zero is direct. A point outside $I$ adds a round trip from the nearer endpoint. Dropping the constant $c\lvert p\rvert$ leaves a quadratic plus twice the cost of this detour.

Write $I=[l,u]$. If $t$ lies inside $I$, the continuous solution is $t$. Below $l$, the unconstrained stationary point on the left is $t+2c/a$, which may move as far as $l$. Above $u$ it is $t-2c/a$, which may move as far as $u$. Thus

$$
x^*=\begin{cases}
\min(l,t+2c/a), & t<l,\\
t, & l\le t\le u,\\
\max(u,t-2c/a), & t>u .
\end{cases}
$$

The objective is convex, so an integer minimizer is either the floor or ceiling of $x^*$. The solver evaluates both losses, choosing the lower integer on an exact floating-point tie.

**Example.** Start short 500 shares and use $2c/a=20$ shares. A target of −450 calls for buying 50 now and 450 at exit. Total turnover equals the 500 shares required to close the original hedge. A target of −550 gives an optimum of −530. Selling the extra 30 shares now adds 60 shares of round-trip turnover. [Final-night decisions on one 2022 SPX position](../results/horizon-example.csv)

![Order for the next close against the desired position, starting short 500 shares, for one-step and for one, two and five nights left](../results/horizon-decisions.png)

## Several nights against a fixed target

Start flat and hold one position for $T$ nights against a fixed target $t$ with one forced unwind. The loss $T\tfrac a2(x-t)^2+2c\lvert x\rvert$ is minimized at $x^*=\operatorname{sign}(t)\max(\lvert t\rvert-2c/(Ta),0)$. $T=1$ is the final-night rule above with $p=0$. More generally, with zero target shock, $n$ nights left and any inventory $p$, the dynamic program's decision is the final-night formula with $2c/a$ replaced by $2c/(na)$.

The one-step rule (`model.cost_aware`) uses half-width $c/a$ because it charges only the entry fee against one night of risk. That coincides with the static rule at $T=2$, so a planner with more than two nights left opens a larger hedge; at $T=5$ the half-width is $0.4\,c/a$. For example, with $t=-50$ and $c/a=25$, one-step opens at −25 and five-night at −40. A positive target shock moves the opening back toward one-step: the same example gives −37 at $s=10$ and −28 at $s=40$. The entry ablation in the [panel](PANEL.md) shows this opening decision accounts for most of five-night's advantage over one-step.

## Several nights with a moving target

At each decision, future signal targets follow a recombining tree with equiprobable increments $+s$ and $-s$ in shares. The current order is chosen before the next target shock. Future orders adapt to the shocks as they arrive. The solve holds $a$, $c$ and the estimated shock size $s$ fixed. Each subsequent historical decision rebuilds the tree using information available at its own signal close.

With $n$ nights left, the value in dollars is

$$
V_0(p,t)=c\lvert p\rvert,
$$

$$
V_n(p,t)=\min_{x\in\mathbb Z}\left[
c\lvert x-p\rvert+\frac a2(x-t)^2+
\frac{V_{n-1}(x,t-s)+V_{n-1}(x,t+s)}2\right].
$$

Setting $n=1$ recovers the final-night loss. Over $n$ nights, the possible decision targets lie between $t-(n-1)s$ and $t+(n-1)s$. The grid runs from the floor of the smallest of all targets, $p$, and zero, to the ceiling of the largest. Projecting an entire path of positions onto this interval can only reduce each distance to its target. Projection also contracts the distance between consecutive positions and leaves the initial position and zero unchanged. Consequently this finite integer grid contains an optimal policy.

For each node and each prior position $i$, the solver needs the minimum of $f(j)+c\lvert i-j\rvert$ over candidate shares $j$. For $j\le i$, this is $ci+\min_{j\le i}(f(j)-cj)$. For $j\ge i$, it is $-ci+\min_{j\ge i}(f(j)+cj)$. Prefix and suffix minima therefore solve a whole node in linear time. With $G$ grid points the recombining tree costs $O(n^2G)$ time and $O(nG)$ memory. The root scans positions in ascending order and retains the first minimum.

## Why a longer horizon can give exactly the same trade

Let $k$ be the one-step integer optimum and $C(x)$ the expected cost after the current action. Every future value function is $c$-Lipschitz in incoming position: switching the starting position by one share changes the first trade cost by at most $c$, and the same subsequent policy stays available. The value is also discrete convex in incoming position. The terminal cost $c\lvert p\rvert$ has nondecreasing first differences. Taking expectations, adding quadratic tracking loss and minimizing over trades against the convex proportional cost preserve this property (the latter is a discrete infimal convolution). Consequently, checking both feasible neighbors of $k$ suffices to verify a global optimum of the full objective. At a grid endpoint only the inward neighbor is relevant, and a singleton grid has no competitor.

There is an exact sufficient condition for $C$ to be constant on $k-1,k,k+1$:

$$
a\left(s-\lvert t-k\rvert-\tfrac12\right)>2c.
$$

At the up child, raising any action $j\le k$ by one share saves at least $a(t+s-k-1/2)$ in tracking loss. Immediate trade cost and later value together can rise by at most $2c$, so every up-child optimal action is at least $k+1$. Similarly every down-child optimal action is at most $k-1$. For all three initial inventories, the up-child value therefore slopes at $-c$ per incoming share and the down-child value at $+c$. The equal-probability average is flat. Adding this flat continuation to the one-step objective keeps $k$ optimal.

The cancellation is a property of the two-point forecast: it needs both children to trade through the neighborhood of $k$. A forecast that gives the next target positive probability of landing near the current position, such as a trinomial step, need not give a flat continuation. `continuation_check` in `horizon.py` verifies the inequality in exact rational arithmetic and checks the grid's neighbor differences numerically. All 56 pre-final 2022 SPX decisions satisfied it; on the 2024 SPY sample it held on 0 of 132 ([2022 SPX](../results/horizon-continuation.csv) · [2024 SPY](../results/spy2024/horizon-continuation.csv)).

## Does a skewed forecast change the five-night hedge?

The 2022 SPX agreement between five-night and final-night only does not show that horizon information is worthless. To test the shape of the forecast while holding its mean and variance fixed, let the next target increment have standard deviation $s$ and probability $p$ of an increase, with

$$
u=s\sqrt{(1-p)/p},\qquad d=-s\sqrt{p/(1-p)}.
$$

Their mean is zero and their variance is $s^2$ for every $0<p<1$. Where the up branch buys and the down branch sells across neighboring starting inventories, the expected marginal continuation cost is $(1-2p)c$, which is zero only for equal weights.

| Market panel | Up probability | Changed decisions on the same pre-final inventory | Different positions over the actual five-night paths | Risk-and-cost score per interval |
|---|---:|---:|---:|---:|
| 2022 SPX | 0.4 | 53/56 | 57/70 | $33.388 |
| 2022 SPX | 0.5 | 0/56 | 0/70 | $33.461 |
| 2022 SPX | 0.6 | 51/56 | 57/70 | $33.634 |
| 2024 SPY | 0.4 | 19/132 | 79/165 | $1.515 |
| 2024 SPY | 0.5 | 0/132 | 0/165 | $1.521 |
| 2024 SPY | 0.6 | 8/132 | 17/165 | $1.520 |

Counts are relative to the symmetric five-night strategy. The first count gives both policies the same incoming inventory and excludes final-night decisions, whose rule does not depend on $p$. The second lets each policy carry its own previous position. The symmetric setting reproduces both original five-night ledgers. The exact SPX agreement is sensitive to small changes in the forecast, but the changes in measured costs and risk are much smaller than the action counts suggest. These scenarios are post hoc and uncalibrated.

Run `python -m hedgelab.skew_check --download` (base requirements plus `pyarrow==19.0.1`; `--spx-data` and `--etf-data` reuse downloads). [Results](../results/target-skew.csv)

## When does looking five nights ahead change the answer?

A controlled example isolates how quickly the desired hedge moves. Start with a target of −500 shares and no shares held, a \$0.04 one-way charge per share, SPY dollar-change variance of 25, and risk aversion of 0.0001 per dollar. The one-step no-trade half-width is 16 shares. Across five nights, average each strategy's cumulative quadratic tracking penalty and trading costs over **all 16 possible four-move paths**. All policies face the same targets and terminal liquidation. The table is the optimizer's planning objective in dollars per episode, not a historical result.

| Night-to-night target move, shares | One-step | Final-night only (`last-night` in the CSV) | Five-night |
|---:|---:|---:|---:|
| 0 | \$40.320 | \$40.320 | \$39.745 |
| 8 | \$40.505 | \$40.435 | \$40.233 |
| 16 | \$41.380 | \$41.220 | \$41.065 |
| 24 | \$42.335 | \$42.140 | \$42.090 |
| 32 | \$43.520 | \$43.280 | \$43.253 |
| 50 | \$46.400 | \$46.080 | \$46.080 |
| 100 | \$54.400 | \$54.080 | \$54.080 |

A stable target makes the entry decision matter: when the target is fixed at −500, five-night spreads the cost of opening and closing the hedge over five nights of protection, and final-night only behaves like one-step. With large moves, the final-night rule captures the whole modeled benefit. A misspecified planner can lose the advantage: assuming 50-share moves when the target stays fixed, all three score \$40.32. Run `python -m hedgelab.scenarios` for all 33 policy/scenario rows. [Full output](../results/horizon-scenarios.csv)

## What the objective measures

The tree minimizes expected cumulative trading cost plus a modeled quadratic penalty for deviating from the share target. It is a model of future targets and a first-order proxy for hedge risk. The historical ledger instead measures actual option and share price changes, dividends, and assumed execution costs on the common trading dates. Realized hedging-error volatility and net P&L can rank policies differently from the tree's expected objective, especially after large moves or changes in implied volatility.

## 2022 SPX horizon study: design as written

This design was written after the September–December 2022 [SPX baseline](SPX.md) and before its horizon policies were scored. The text is unchanged apart from policy names and links.

This extension addresses a question raised by the September–December 2022 pilot. When the desk knows the date on which it must unwind, how much does it gain by using that information in its earlier trades? The desk holds the option for five nights even though the contract is still weeks from expiry. "Horizon" refers to desk inventory, not option maturity.

**Matched experiment.** Run the incumbent one-step cost-aware optimizer, a challenger that changes only the final night's decision, and a dynamic program that looks ahead all five nights. Use the same contracts, histories, trading clock, integer shares and P&L engine. Keep the 1 bp one-way SPY cost, dollar risk aversion 0.0001, and original option filters. Fix the unit SPY cost and estimated variance at their signal-date values inside each planning problem; charge realized costs at the execution price. Use only information available at the preceding session close for all three policies.

Use the same statistical hedge target for every optimizer. In the dynamic program, forecast equal-probability up/down changes in this target at each subsequent step. Size this move using the RMS of up to 20 market-day median absolute changes in matched statistical targets on near-the-money puts (absolute strike/spot distance at most 3%, yesterday's eligible universe), with at least 10 daily observations. This is a model of hedge-target changes. Re-estimate at each decision. No fitted network or strategy selection.

**Endpoints.** Primary outcome is the change in a dollar-per-interval risk-and-cost score: mean modeled SPY cost (including entry and exit) plus half of risk aversion times the sample variance of gross daily hedged P&L. Lower is better. The option book and its spread costs are common to all three policies. Compare final-night only minus incumbent, five-night minus incumbent, and five-night minus final-night only. Report estimates and paired 95% percentile intervals from 5,000 whole-episode resamples using seed 2022; each resample recalculates its variance. Treat intervals as descriptive with this few episodes. An interval entirely below zero on a new period supports an improvement for that comparison. Report the individual components even if the score improves. Worst daily net P&L, turnover and direction of penultimate trades are secondary endpoints.

**Validation status and selection rule.** The entire July–December 2022 sample is development data for this extension. The original test values informed the research question. Freeze the design before evaluating new data. For an external replication, prioritize quote-inclusive SPX monthly options and aligned unadjusted SPY closes and distributions, with documented root/expiry/Greek units. Use the earliest complete, eligible block available outside 2022H2 from a reproducible source, skipping initial warm-up (at least 43 sessions) and running all subsequent complete five-night episodes; do not select dates by performance. Disclose the available date range, source limitations and any protocol deviations, including a change of instrument. If eligible data are unavailable, keep the external test pending and distinguish simulation checks from observations on a new market period.

**Result.** On the 14 SPX positions, five-night and final-night only chose identical orders and both scored \$0.272 per interval below one-step (paired 95% interval −\$0.521 to −\$0.049). These dates also motivated the rule, so they are not an independent test. Run `python -m hedgelab.horizon_study --download`. [Summary](../results/horizon-summary.csv) · [Paired differences](../results/horizon-paired.csv) · [Decisions by night](../results/horizon-decisions.csv) · [Trade direction](../results/horizon-direction.csv) · [Schedule](../results/horizon-schedule.csv)
