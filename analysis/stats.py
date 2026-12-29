"""Statistics for the agent vs. human analysis. Pure functions, no file access.

Every bootstrapped measure is a function of column sums over pairs, so a resample of conflict
blocks is one matrix product. A "metric" takes an array whose last axis holds those sums.
"""
from math import comb

import numpy as np

SEED = 42
LABELS = ["Same", "Different", "Unclear"]
VERDICTS = LABELS + ["No verdict"]


def ratio(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    return np.divide(a, b, out=np.full(np.broadcast(a, b).shape, np.nan), where=b != 0)


def wilson(k, n, z=1.96):
    """95% interval for a proportion (as in software-id-resolution/analysis/analyze_round3.py)."""
    if n == 0:
        return [None, None]
    p, d = k / n, 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [max(0.0, round(float(mid - half), 4)), min(1.0, round(float(mid + half), 4))]


def share(k, n):
    return {"k": int(k), "n": int(n), "share": round(k / n, 4) if n else None, "ci95": wilson(int(k), int(n))}


def coefficients(N):
    """(percent agreement, Krippendorff alpha, Gwet AC1) from an items x categories count matrix.

    Ported from software-id-resolution/analysis/analyze_round3.py; items need at least 2 ratings.
    """
    N = np.asarray(N, float)
    N = N[N.sum(axis=1) >= 2]
    if len(N) == 0:
        return (np.nan,) * 3
    m = N.sum(axis=1)
    per_item = (N * (N - 1)).sum(axis=1) / (m * (m - 1))
    p = N.sum(axis=0) / N.sum()
    p = p[p > 0]
    observed = per_item.mean()
    expected = 1 - (p ** 2).sum()
    alpha = 1.0 if expected == 0 else 1 - (1 - (per_item * m).sum() / m.sum()) / expected
    if len(p) < 2:
        return observed, alpha, np.nan
    chance = (p * (1 - p)).sum() / (len(p) - 1)
    return observed, alpha, (observed - chance) / (1 - chance)


def bootstrap_sums(X, clusters, n_boot, seed=SEED, chunk=500):
    """n_boot x k sums of X's columns, resampling whole clusters with replacement."""
    X = np.asarray(X, float)
    _, idx = np.unique(np.asarray(clusters, dtype=str), return_inverse=True)
    C = np.zeros((idx.max() + 1, X.shape[1]))
    np.add.at(C, idx, X)
    rng, n, out = np.random.default_rng(seed), len(C), []
    for start in range(0, n_boot, chunk):
        size = min(chunk, n_boot - start)
        out.append(rng.multinomial(n, np.full(n, 1 / n), size=size) @ C)
    return np.concatenate(out)


def interval(values):
    """95% percentile interval; [None, None] if the measure is never defined."""
    if np.isnan(values).all():
        return [None, None]
    lo, hi = np.nanpercentile(values, [2.5, 97.5])
    return [round(float(lo), 4), round(float(hi), 4)]


def estimate(metric, X, clusters, n_boot):
    """Point estimate and 95% percentile interval of every value the metric returns."""
    X = np.asarray(X, float)
    point, boot = metric(X.sum(axis=0)), metric(bootstrap_sums(X, clusters, n_boot))
    return {k: {"value": None if np.isnan(point[k]) else round(float(point[k]), 4), "ci95": interval(boot[k])} for k in point}


# --- Round 3: agent against several annotators -------------------------------------------------

def round3_rows(labels, verdict, treatment="three_label"):
    """(agent score, annotator score) for one pair, or None if the pair cannot be used.

    unclear_out drops every Unclear, from annotators and agent alike. "No verdict" is kept and
    never matches.
    """
    if treatment == "unclear_out":
        if verdict == "Unclear":
            return None
        labels = [l for l in labels if l != "Unclear"]
    if len(labels) < 2:
        return None
    n = len(labels)
    same = sum(labels[i] == labels[j] for i in range(n) for j in range(i + 1, n))
    return sum(l == verdict for l in labels) / n, same / (n * (n - 1) / 2)


def round3_metric(s):
    agent, human = ratio(s[..., 0], s[..., 2]), ratio(s[..., 1], s[..., 2])
    return {"agent": agent, "annotators": human, "difference": agent - human}


def two_way_bootstrap(L, V, clusters, n_annotators, n_boot, seed=SEED):
    """Interval of the round 3 difference, resampling conflict blocks and annotators.

    L is a list of [(annotator index, label), ...] per pair and V the agent verdicts. A resampled
    annotator's labels count as often as the annotator was drawn; pairs left with fewer than two
    different annotators drop out.
    """
    n = len(L)
    k = max(len(x) for x in L)
    who = np.full((n, k), n_annotators)          # the extra index has weight 0
    lab = np.full((n, k), -1)
    codes = {l: i for i, l in enumerate(VERDICTS)}
    for i, x in enumerate(L):
        for j, (a, l) in enumerate(x):
            who[i, j], lab[i, j] = a, codes[l]
    hit = lab == np.array([codes[v] for v in V])[:, None]
    pairs = [(i, j) for i in range(k) for j in range(i + 1, k)]
    eq = np.stack([lab[:, i] == lab[:, j] for i, j in pairs], 1)
    _, idx = np.unique(np.asarray(clusters, dtype=str), return_inverse=True)
    m, rng, out = idx.max() + 1, np.random.default_rng(seed), []
    for _ in range(n_boot):
        w = np.append(rng.multinomial(n_annotators, np.full(n_annotators, 1 / n_annotators)), 0)[who]
        block = rng.multinomial(m, np.full(m, 1 / m))[idx]
        wp = np.stack([w[:, i] * w[:, j] for i, j in pairs], 1)
        ok = (wp.sum(1) > 0) & (block > 0)
        if not ok.any():
            continue
        d = (w * hit).sum(1)[ok] / w.sum(1)[ok] - (wp * eq).sum(1)[ok] / wp.sum(1)[ok]
        out.append(np.average(d, weights=block[ok]))
    return interval(np.array(out))


def yardstick_rows(labels, verdict, references=("Same", "Different", "Unclear")):
    """Sums over the leave-one-out comparisons of one pair whose other two labels agree.

    Columns: comparisons, then match / opposite / unclear / no verdict for the left-out annotator
    and the same four for the agent.
    """
    row = np.zeros(9)
    for i, own in enumerate(labels):
        rest = labels[:i] + labels[i + 1:]
        if len(rest) != 2 or rest[0] != rest[1] or rest[0] not in references:
            continue
        row[0] += 1
        for offset, answer in ((1, own), (5, verdict)):
            kind = (0 if answer == rest[0] else 3 if answer == "No verdict" else 2 if answer == "Unclear"
                    else 1 if rest[0] != "Unclear" else None)
            if kind is not None:   # Same/Different against an agreed Unclear is only "not a match"
                row[offset + kind] += 1
    return row


def yardstick_metric(s):
    out = {}
    for name, o in (("annotator", 1), ("agent", 5)):
        for i, kind in enumerate(("match", "opposite", "unclear", "no_verdict")):
            out[f"{name}_{kind}"] = ratio(s[..., o + i], s[..., 0])
    out["match_difference"] = out["agent_match"] - out["annotator_match"]
    return out


# --- One verdict against one reference label ---------------------------------------------------

def confusion_rows(reference, verdict):
    """One-hot row per pair over the 3 x 4 cells (reference label x verdict)."""
    X = np.zeros((len(reference), 12))
    for i, (r, v) in enumerate(zip(reference, verdict)):
        X[i, LABELS.index(r) * 4 + VERDICTS.index(v)] = 1
    return X


def decisive_metric(s):
    """Measures on Same/Different references. Unclear and missing verdicts count as misses."""
    ss, sd = s[..., 0], s[..., 1]
    ds, dd = s[..., 4], s[..., 5]
    n_same, n_diff = s[..., 0:4].sum(-1), s[..., 4:8].sum(-1)
    answered = ss + sd + ds + dd
    out = {"accuracy": ratio(ss + dd, n_same + n_diff), "coverage": ratio(answered, n_same + n_diff),
           "accuracy_answered": ratio(ss + dd, answered),
           "precision_same": ratio(ss, ss + ds), "recall_same": ratio(ss, n_same),
           "precision_different": ratio(dd, dd + sd), "recall_different": ratio(dd, n_diff),
           "false_same": ratio(ds, n_diff), "false_different": ratio(sd, n_same)}
    f1 = [ratio(2 * ss, n_same + ss + ds), ratio(2 * dd, n_diff + dd + sd)]
    out["macro_f1"] = (f1[0] + f1[1]) / 2
    out["alpha"], out["ac1"] = two_rater(np.stack([ss, sd, ds, dd], -1), 2)
    return out


def three_label_metric(s):
    """Agreement on all three labels, over pairs with a verdict (alpha, AC1) or all pairs (accuracy)."""
    cells = np.stack([s[..., r * 4 + v] for r in range(3) for v in range(3)], -1)
    alpha, ac1 = two_rater(cells, 3)
    return {"accuracy": ratio(cells[..., [0, 4, 8]].sum(-1), s.sum(-1)), "alpha": alpha, "ac1": ac1}


def two_rater(cells, q):
    """(alpha, AC1) from a flattened q x q table; equals coefficients() for two ratings per item."""
    T = cells.reshape(cells.shape[:-1] + (q, q))
    n = T.sum((-1, -2))
    observed = ratio(np.trace(T, axis1=-2, axis2=-1), n)
    p = ratio(T.sum(-1) + T.sum(-2), (2 * n)[..., None])
    expected = 1 - (p ** 2).sum(-1)
    used = (p > 0).sum(-1)
    chance = ratio((p * (1 - p)).sum(-1), used - 1)
    alpha = np.where(expected == 0, 1.0, 1 - ratio(1 - observed, expected))
    return alpha, ratio(observed - chance, 1 - chance)


def mcnemar_exact(b, c):
    """Two-sided exact McNemar p-value from the two discordant counts."""
    n = b + c
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)
