import unittest

import numpy as np
import pandas as pd

from hedgelab.inference_audit import POLICIES, circular_blocks, episode_moments, statistics


class PairedInferenceTests(unittest.TestCase):
    def test_repeated_episode_recomputes_pooled_variance_and_all_costs(self):
        rows = []
        for i, policy in enumerate(POLICIES):
            for day in (1, 2):
                for step in range(6):
                    rows.append(dict(policy=policy, episode=day, step=step, date=day * 10 + step,
                                     contract=str(day), gross=step * day * (i + 1),
                                     spy_cost=2 + day if step in (0, 5) else 0))
        ledger = pd.DataFrame(rows)
        _, moments = episode_moments(ledger)
        stats = statistics(moments, np.array([[1, 0, 1]]))
        for i, policy in enumerate(POLICIES):
            sample = pd.concat([ledger.loc[(ledger.policy == policy) & (ledger.episode == day)]
                                for day in [2, 1, 2]])
            gross = sample.loc[sample.step > 0, "gross"]
            cost = sample.spy_cost.sum() / len(gross)
            np.testing.assert_allclose(stats[0, i], [gross.std(), cost, 0.00005 * gross.var() + cost])

    def test_blocks_keep_neighbors_and_trim_to_episode_count(self):
        ids = circular_blocks(7, 3, 300, np.random.default_rng(0))
        self.assertEqual(ids.shape, (300, 7))
        for i in (1, 2, 4, 5):
            np.testing.assert_array_equal(ids[:, i], (ids[:, i - 1] + 1) % 7)


if __name__ == "__main__":
    unittest.main()
