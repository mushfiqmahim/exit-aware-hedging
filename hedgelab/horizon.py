"""Integer-share hedges with a known exit date and proportional trading costs."""
import math
from fractions import Fraction
from numbers import Integral

import numpy as np

from .model import cost_aware


def _risk_scale(target, previous, variance, cost, risk_aversion):
    if not isinstance(previous, Integral):
        raise ValueError("The current position must be an integer number of shares")
    if not all(map(math.isfinite, (target, variance, cost, risk_aversion))):
        raise ValueError("Model parameters must be finite")
    curvature = risk_aversion * variance
    if variance <= 0 or risk_aversion <= 0 or not math.isfinite(curvature) or curvature <= 0:
        raise ValueError("The tracking-loss curvature must be positive and finite")
    if cost < 0:
        raise ValueError("Trading costs must be nonnegative")
    return curvature


def final_night(target, previous, variance, cost, risk_aversion):
    """Minimize tracking risk plus today's trade and tomorrow's forced unwind.

    Costs per share are the same in both directions and on both days in the
    planning model. Ties between adjacent integer optima favor the lower share
    position, matching the one-step benchmark.
    """
    curvature = _risk_scale(target, previous, variance, cost, risk_aversion)
    low, high = sorted((previous, 0))
    if target < low:
        optimum = min(low, target + 2 * cost / curvature)
    elif target > high:
        optimum = max(high, target - 2 * cost / curvature)
    else:
        optimum = target

    def loss(position):
        return (curvature / 2 * (position - target) ** 2
                + cost * (abs(position - previous) + abs(position)))

    return min((math.floor(optimum), math.ceil(optimum)), key=loss)


def _with_trade_cost(action_values, shares, cost):
    """Compute min_j (action_values[j] + cost * |j-i|) at all prior shares i."""
    charges = shares * cost
    from_left = np.minimum.accumulate(action_values - charges) + charges
    from_right = np.minimum.accumulate((action_values + charges)[::-1])[::-1] - charges
    return np.minimum(from_left, from_right)


def dynamic_hedge(target, previous, variance, cost, risk_aversion, nights, target_step, *,
                  up_probability=0.5):
    """Solve a finite-horizon tracking problem under a recombining target tree.

    The current action uses the latest available signal. Future targets have
    independent increments with zero mean and standard deviation target_step.
    The default branches are equiprobable. Future decisions adapt to those
    signals. Variance and cost per share are held fixed within each solve. The
    last position pays the same per-share cost to unwind. Returns the integer
    share position to hold after the next close.
    """
    _check_tree(nights, target_step)
    if not 0 < up_probability < 1:
        raise ValueError("Expected an up-branch probability strictly between zero and one")
    if nights == 1:
        return final_night(target, previous, variance, cost, risk_aversion)
    curvature = _risk_scale(target, previous, variance, cost, risk_aversion)
    shares, continuation = _continuation(target, previous, curvature, cost, nights, target_step,
                                         up_probability)
    root_values = (curvature / 2 * (shares - target) ** 2
                   + cost * np.abs(shares - previous) + continuation)
    return int(shares[np.argmin(root_values)])


def _check_tree(nights, target_step):
    if not isinstance(nights, Integral) or nights <= 0:
        raise ValueError("Expected a positive integer number of remaining nights")
    if not math.isfinite(target_step) or target_step < 0:
        raise ValueError("The target shock must be finite and nonnegative")


def _continuation(target, previous, curvature, cost, nights, target_step, up_probability=0.5):
    """Return the exact integer grid and the expected cost after the root action."""
    down_probability = 1 - up_probability
    unit = math.sqrt(up_probability * down_probability)
    up_move = down_probability / unit * target_step
    down_move = up_probability / unit * target_step
    # Projecting every action onto this interval weakly reduces every risk
    # term and every trade, including the first trade and terminal unwind.
    lower = math.floor(min(0, previous, target - (nights - 1) * down_move))
    upper = math.ceil(max(0, previous, target + (nights - 1) * up_move))
    shares = np.arange(lower, upper + 1, dtype=float)
    # The terminal layer has no target dependence: every branch must unwind.
    following = [cost * np.abs(shares)] * (nights + 1)
    for depth in range(nights - 1, 0, -1):
        layer = []
        for up_moves in range(depth + 1):
            node_target = target + (up_moves - depth * up_probability) / unit * target_step
            tracking = curvature / 2 * (shares - node_target) ** 2
            continuation = (down_probability * following[up_moves]
                            + up_probability * following[up_moves + 1])
            layer.append(_with_trade_cost(tracking + continuation, shares, cost))
        following = layer
    return shares, down_probability * following[0] + up_probability * following[1]


def continuation_check(target, previous, variance, cost, risk_aversion, nights, target_step):
    """Inspect the continuation term around the one-step action on the DP grid.

    The floating-point flatness flag is descriptive. The separate sufficient
    shock test certifies branch cancellation directly from input parameters.
    """
    _check_tree(nights, target_step)
    if nights < 2:
        raise ValueError("The continuation diagnostic requires at least two nights")
    curvature = _risk_scale(target, previous, variance, cost, risk_aversion)
    candidate = cost_aware(target, previous, variance, cost, risk_aversion)
    shares, future = _continuation(target, previous, curvature, cost, nights, target_step)
    index = candidate - int(shares[0])
    adjacent = np.array([i for i in (index - 1, index + 1) if 0 <= i < len(shares)], dtype=int)
    immediate = curvature / 2 * (shares - target) ** 2 + cost * np.abs(shares - previous)
    differences = future[adjacent] - future[index]
    margins = immediate[adjacent] - immediate[index] + differences
    # Dollar-scale roundoff screen; the analytic certificate below does not
    # require equality tests on the numeric Bellman values.
    local = np.append(adjacent, index)
    scale = max(1.0, np.max(np.abs(future[local])), np.max(immediate[local]),
                cost * np.max(np.abs(shares)))
    tolerance = 128 * nights * np.finfo(float).eps * scale
    max_change = np.max(np.abs(differences), initial=0.0)
    min_margin = float(np.min(margins)) if len(adjacent) else math.inf
    # At both first children the later continuation is c-Lipschitz in prior
    # inventory. A quadratic improvement larger than 2c per share dominates
    # both current and future trading costs even in their worst directions.
    # Compare the exact rationals represented by the input floats. A rounded
    # subtraction near the boundary must not turn a tie into a proof.
    separation = Fraction(float(target_step)) - abs(Fraction(float(target)) - candidate)
    proven = Fraction(float(curvature)) * (separation - Fraction(1, 2)) > 2 * Fraction(float(cost))
    return dict(candidate=candidate, neighbor_count=len(adjacent),
                max_continuation_change=float(max_change), roundoff_tolerance=float(tolerance),
                min_total_margin=min_margin, flat=bool(max_change <= tolerance),
                strict_optimum=bool(min_margin > tolerance), shock_certificate=proven)
