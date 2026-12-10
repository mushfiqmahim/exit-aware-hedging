"""Exact five-night scenario checks for the economic effect of a forced exit."""
import argparse
import csv
from itertools import product
from pathlib import Path

from .horizon import dynamic_hedge, final_night
from .model import cost_aware


def evaluate(policy, target_moves, exit_cost_multiple, forecast_move=50.0):
    """Average over all 16 equiprobable paths, charging the true terminal cost."""
    variance, aversion, cost = 25.0, 1e-4, 0.04
    risk_sum = 0.0
    cost_sum = 0.0
    paths = list(product((-1, 1), repeat=4))
    for jumps in paths:
        previous, target = 0, -500.0
        for night in range(5):
            if policy == "five-night":
                shares = dynamic_hedge(target, previous, variance, cost,
                                       aversion, 5 - night, forecast_move)
            elif policy == "last-night" and night == 4:
                shares = final_night(target, previous, variance, cost, aversion)
            elif policy in {"last-night", "one-step"}:
                shares = cost_aware(target, previous, variance, cost, aversion)
            else:
                raise ValueError(f"Unknown policy {policy}")
            risk_sum += aversion * variance * (shares - target) ** 2 / 2
            cost_sum += cost * abs(shares - previous)
            previous = shares
            if night < 4:
                target += jumps[night] * target_moves
        cost_sum += cost * exit_cost_multiple * abs(previous)
    return risk_sum / len(paths), cost_sum / len(paths)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("work/scenarios.csv"))
    args = parser.parse_args()
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with args.output.open("w", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["forecast_target_move", "true_target_move", "true_exit_cost_multiple", "policy",
                         "tracking_penalty_usd", "trading_cost_usd", "model_loss_usd"])
        scenarios = [(step, step, 1) for step in [0, 8, 16, 24, 32, 50, 100]]
        scenarios += [(50, 0, 1), (50, 100, 1), (50, 50, 0.5), (50, 50, 2)]
        for forecast, move, terminal in scenarios:
            for policy in ("one-step", "last-night", "five-night"):
                risk, cost = evaluate(policy, move, terminal, forecast)
                writer.writerow([forecast, move, terminal, policy, f"{risk:.6f}",
                                 f"{cost:.6f}", f"{risk + cost:.6f}"])


if __name__ == "__main__":
    main()
