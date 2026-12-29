"""Tests for analysis/ on made-up labels.  uv run --group analysis python -m unittest tests.test_analysis"""
import json
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "analysis"))
import analyze  # noqa: E402
import build_inputs  # noqa: E402
import stats as st  # noqa: E402

S, D, U, N = "Same", "Different", "Unclear", "No verdict"


def value(metric, rows):
    return {k: float(v) for k, v in metric(np.array(rows, float).sum(axis=0)).items()}


class TestStats(unittest.TestCase):
    def test_coefficients_known_values(self):
        # 10 items, 2 raters: 4 both Same, 4 both Different, 2 split. Observed 0.8, p = 0.5 each.
        N2 = [[2, 0]] * 4 + [[0, 2]] * 4 + [[1, 1]] * 2
        observed, alpha, ac1 = st.coefficients(N2)
        self.assertAlmostEqual(observed, 0.8)
        self.assertAlmostEqual(alpha, 0.6)
        self.assertAlmostEqual(ac1, 0.6)

    def test_two_rater_matches_coefficients(self):
        rng = np.random.default_rng(0)
        for q in (2, 3):
            T = rng.integers(1, 20, (q, q))
            items = []
            for i in range(q):
                for j in range(q):
                    row = np.zeros(q)
                    row[i] += 1
                    row[j] += 1
                    items += [row] * T[i, j]
            _, alpha, ac1 = st.coefficients(items)
            np.testing.assert_allclose(st.two_rater(T.reshape(-1).astype(float), q), (alpha, ac1))

    def test_round3_rows(self):
        self.assertEqual(st.round3_rows([S, S, D], S), (2 / 3, 1 / 3))
        self.assertEqual(st.round3_rows([S, S, S], N), (0, 1))
        self.assertEqual(st.round3_rows([S, S, U], S, "unclear_out"), (1, 1))
        self.assertIsNone(st.round3_rows([S, U, U], S, "unclear_out"))
        self.assertIsNone(st.round3_rows([S, S, D], U, "unclear_out"))
        self.assertEqual(st.round3_rows([S, S, D], N, "unclear_out"), (0, 1 / 3))

    def test_agent_copying_an_annotator_scores_at_least_as_well(self):
        # Matching oneself is counted for the agent, so its expected score is (1 + 2a) / 3.
        labels = [[S, S, D], [D, D, D], [S, U, D], [S, S, S]]
        s = value(st.round3_metric, [(*st.round3_rows(l, l[0]), 1) for l in labels])
        self.assertAlmostEqual(s["agent"], (2 / 3 + 1 + 1 / 3 + 1) / 4)
        self.assertAlmostEqual(s["annotators"], (1 / 3 + 1 + 0 + 1) / 4)

    def test_yardstick(self):
        # Only the third annotator has two agreeing colleagues: it says Different, the agent Same.
        np.testing.assert_array_equal(st.yardstick_rows([S, S, D], S), [1, 0, 1, 0, 0, 1, 0, 0, 0])
        np.testing.assert_array_equal(st.yardstick_rows([S, S, S], U), [3, 3, 0, 0, 0, 0, 0, 3, 0])
        np.testing.assert_array_equal(st.yardstick_rows([S, S, S], N), [3, 3, 0, 0, 0, 0, 0, 0, 3])
        np.testing.assert_array_equal(st.yardstick_rows([U, U, S], S), [1, 0, 0, 0, 0, 0, 0, 0, 0])
        self.assertEqual(st.yardstick_rows([U, U, S], S, (S, D))[0], 0)

    def test_decisive_metric_by_hand(self):
        ref = [S] * 4 + [D] * 4
        ver = [S, S, S, D, D, D, S, N]
        m = value(st.decisive_metric, st.confusion_rows(ref, ver))
        self.assertAlmostEqual(m["accuracy"], 5 / 8)
        self.assertAlmostEqual(m["coverage"], 7 / 8)
        self.assertAlmostEqual(m["accuracy_answered"], 5 / 7)
        self.assertAlmostEqual(m["precision_same"], 3 / 4)
        self.assertAlmostEqual(m["recall_different"], 2 / 4)
        self.assertAlmostEqual(m["false_same"], 1 / 4)
        self.assertAlmostEqual(m["false_different"], 1 / 4)
        self.assertAlmostEqual(m["macro_f1"], (3 / 4 + 4 / 7) / 2)

    def test_perfect_agent(self):
        X = st.confusion_rows([S, D] * 10, [S, D] * 10)
        e = st.estimate(st.decisive_metric, X, range(20), 200)
        for k in ("accuracy", "macro_f1", "alpha", "ac1"):
            self.assertEqual((e[k]["value"], e[k]["ci95"]), (1, [1, 1]))
        self.assertEqual(e["false_same"]["ci95"], [0, 0])

    def test_bootstrap_keeps_clusters_together(self):
        # Two clusters with sizes 3 and 1: a resample can only have 2, 4 or 6 pairs.
        sums = st.bootstrap_sums(np.ones((4, 1)), ["a", "a", "a", "b"], 500)
        self.assertEqual(set(sums[:, 0]), {2, 4, 6})
        np.testing.assert_array_equal(sums, st.bootstrap_sums(np.ones((4, 1)), ["a", "a", "a", "b"], 500))

    def test_two_way_bootstrap(self):
        L = [[(0, S), (1, S), (2, S)], [(1, D), (2, D), (3, D)]] * 10
        V = [S, D] * 10
        self.assertEqual(st.two_way_bootstrap(L, V, range(20), 4, 100), [0, 0])
        self.assertEqual(st.two_way_bootstrap(L, [N] * 20, range(20), 4, 100), [-1, -1])

    def test_mcnemar(self):
        self.assertEqual(st.mcnemar_exact(0, 0), 1)
        self.assertAlmostEqual(st.mcnemar_exact(1, 9), 2 * 11 / 1024)
        self.assertEqual(st.mcnemar_exact(5, 5), 1)


class TestInputs(unittest.TestCase):
    def test_normalise_url(self):
        n = build_inputs.normalise_url
        self.assertEqual(n("https://www.GitHub.com/a/B.git"), "github.com/a/b")
        self.assertEqual(n("http://github.com/a/b/?x=1#y"), "github.com/a/b")
        self.assertNotEqual(n("https://github.com/a/b"), n("https://github.com/a/c"))
        self.assertEqual(n(""), "")

    def test_urls(self):
        data = {"webpage": ["http://x.org/"], "repository": [{"url": "https://github.com/a/b"}], "download": [None]}
        self.assertEqual(build_inputs.urls(data), {"x.org", "github.com/a/b"})


def made_up(n=60, seed=1):
    rng = np.random.default_rng(seed)
    pairs, r3, info = [], [], []
    for i in range(n):
        u, truth = f"p{i}", rng.choice([S, D])
        final = rng.choice([truth, U, ""], p=[.8, .1, .1])
        pairs.append({"pair_uid": u, "conflict_id": f"c{i // 2}", "tuning": i < 4, "final_label": final,
                      "resolution": "round1_confident" if final else "unresolved_soft",
                      "label_before_round3": final, "ignore_bucket": "x" if i == 10 else "",
                      "missing_link": i % 5 == 0, "galaxy": i % 3 == 0, "flagged": i % 7 == 0, "reviewed": i == 12,
                      "shared_url_baseline": S if i % 2 else D})
        for a in rng.choice(6, 3, replace=False):
            r3.append({"pair_uid": u, "annotator": f"A{a}", "label": rng.choice([truth, D, U], p=[.8, .1, .1]),
                       "confidence": "High"})
        for run in analyze.RUNS:
            v = N if i == 20 else rng.choice([truth, S, U], p=[.85, .1, .05])
            info.append({"pair_uid": u, "run": run, "verdict": v, "confidence": "" if v == N else "High",
                         "criterion": "", "pages_opened": i % 3, "pages_failed": i % 2 if i % 3 else 0,
                         "tokens": "" if v == N else 100 + i, "seconds": 1.0})
    return pd.DataFrame(pairs), pd.DataFrame(r3), pd.DataFrame(info)


class TestPipeline(unittest.TestCase):
    def test_end_to_end(self):
        data = made_up()
        a = analyze.analyse(*data, n_boot=200)
        json.dumps(a, allow_nan=False)
        self.assertEqual(json.dumps(a), json.dumps(analyze.analyse(*data, n_boot=200)))
        self.assertEqual(a["data"]["pairs"], 56)      # 4 tuning pairs left out
        self.assertEqual(a["data"]["labelled"] + a["data"]["unresolved"], 56)
        self.assertEqual(a["round3"]["criteria"]["three_label"]["n_pairs"], 56)
        for x in a["accuracy"].values():
            self.assertEqual(sum(sum(r.values()) for r in x["confusion"].values()), a["data"]["labelled"])
        self.assertEqual(len(list(analyze.tables(a))), 4)

    def test_perfect_agent(self):
        pairs, r3, info = made_up()
        truth = pairs.set_index("pair_uid")["final_label"].replace("", U)
        info["verdict"] = info["pair_uid"].map(truth)
        x = analyze.analyse(pairs, r3, info, n_boot=100)["accuracy"]["criteria"]
        self.assertEqual(x["three_label"]["accuracy"]["value"], 1)
        self.assertEqual(x["decisive"]["false_same"]["value"], 0)


if __name__ == "__main__":
    unittest.main()
