#!/usr/bin/env python3
"""
Compare the agent with the human annotators: analysis/input/ -> analysis/output/results.json and tables/.

The 16 tuning pairs are left out of everything except the check against the annotation paper.
See section 0 of curator_condition/ANALYSIS_PLAN.md for what was fixed before scoring.

    uv run --group analysis python analysis/analyze.py
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stats as st  # noqa: E402

HERE = Path(__file__).resolve().parent
RUNS = ("criteria", "original")
MAIN = "criteria"
TREATMENTS = ("three_label", "unclear_out")
YARDSTICKS = {"all": ("Same", "Different", "Unclear"), "decisive": ("Same", "Different"),
              "same": ("Same",), "different": ("Different",)}
# Human-only values printed in software-id-resolution/paper/manual_annotation.md (all 170 pairs).
PAPER = {"alpha_three_label": 0.58, "alpha_unclear_out": 0.78, "third_annotator": 0.84, "comparisons": 380}


def load(folder):
    def read(name):
        return pd.read_csv(folder / name, keep_default_na=False)
    pairs = read("pairs.csv")
    for col in ("tuning", "missing_link", "galaxy", "flagged", "reviewed"):
        pairs[col] = pairs[col].astype(str) == "True"
    return pairs, read("round3_labels.csv"), read("agent_verdicts.csv")


def counts(labels, groups, use):
    return pd.crosstab(groups, labels).reindex(columns=list(use), fill_value=0).to_numpy(float)


def check_paper(r3):
    """The human-only figures must reproduce the annotation paper."""
    alpha3 = st.coefficients(counts(r3["label"], r3["pair_uid"], st.LABELS))[1]
    alpha2 = st.coefficients(counts(r3["label"], r3["pair_uid"], st.LABELS[:2]))[1]
    s = sum(st.yardstick_rows(list(g), "No verdict") for _, g in r3.groupby("pair_uid")["label"])
    got = {"alpha_three_label": round(alpha3, 2), "alpha_unclear_out": round(alpha2, 2),
           "third_annotator": round(s[1] / s[0], 2), "comparisons": int(s[0])}
    if got != PAPER:
        sys.exit(f"Human-only figures {got} do not match the annotation paper {PAPER}")
    return got


def round3(pairs, r3, verdict, n_boot):
    """Agent against the annotators of each round 3 pair."""
    cluster = pairs.set_index("pair_uid")["conflict_id"]
    groups = {u: g for u, g in r3.groupby("pair_uid", sort=True)}
    out = {}
    for t in TREATMENTS:
        def score(skip=None):
            X, used = [], []
            for u, g in groups.items():
                labels = list(g.loc[g["annotator"] != skip, "label"])
                row = st.round3_rows(labels, verdict[u], t)
                if row:
                    X.append((*row, 1))
                    used.append(u)
            return np.array(X, float), used
        X, used = score()
        res = {"n_pairs": len(used), **st.estimate(st.round3_metric, X, cluster[used], n_boot)}
        L = []
        annotators = sorted(r3["annotator"].unique())
        for u in used:
            g = groups[u]
            L.append([(annotators.index(a), l) for a, l in zip(g["annotator"], g["label"])
                      if t == "three_label" or l != "Unclear"])
        res["difference"]["ci95_annotators_too"] = st.two_way_bootstrap(
            L, [verdict[u] for u in used], cluster[used], len(annotators), n_boot)
        loo = [float(st.round3_metric(score(a)[0].sum(axis=0))["difference"]) for a in annotators]
        res["difference"]["leave_one_annotator_out"] = [round(min(loo), 4), round(max(loo), 4)]
        res["agent_verdicts"] = {v: sum(verdict[u] == v for u in groups) for v in st.VERDICTS}
        out[t] = res
    out["label_shares"] = {l: round(float((r3["label"] == l).mean()), 4) for l in st.LABELS}
    out["yardstick"] = {}
    uids = list(groups)
    for name, refs in YARDSTICKS.items():
        X = np.array([st.yardstick_rows(list(groups[u]["label"]), verdict[u], refs) for u in uids])
        keep = X[:, 0] > 0
        out["yardstick"][name] = {
            "n_comparisons": int(X[:, 0].sum()), "n_pairs": int(keep.sum()),
            **st.estimate(st.yardstick_metric, X[keep], cluster[uids][keep], n_boot)}
    return out


def accuracy(d, verdict, n_boot, reference="final_label"):
    """Verdicts against one reference label per pair. d must hold labelled pairs only."""
    v = d["pair_uid"].map(verdict)
    X = st.confusion_rows(d[reference], v)
    decisive = (d[reference] != "Unclear").to_numpy()
    s = X.sum(axis=0).reshape(3, 4).astype(int)
    return {"n_pairs": len(d), "n_decisive": int(decisive.sum()),
            "confusion": {r: dict(zip(st.VERDICTS, map(int, s[i]))) for i, r in enumerate(st.LABELS)},
            "decisive": st.estimate(st.decisive_metric, X[decisive], d["conflict_id"][decisive], n_boot),
            "three_label": st.estimate(st.three_label_metric, X, d["conflict_id"], n_boot)}


def compare_runs(d, verdicts, info, n_boot):
    """Criteria minus original prompt on the Same/Different pairs, plus agreement and cost on all pairs."""
    a, b = (verdicts[r] for r in RUNS)
    dec = d[d["final_label"].isin(["Same", "Different"])]
    ok = [(dec["pair_uid"].map(v) == dec["final_label"]).to_numpy() for v in (a, b)]
    X = np.stack([ok[0], ok[1], np.ones(len(dec))], 1)
    diff = st.estimate(lambda s: {"difference": st.ratio(s[..., 0] - s[..., 1], s[..., 2])},
                       X, dec["conflict_id"], n_boot)["difference"]
    only = int((ok[0] & ~ok[1]).sum()), int((~ok[0] & ok[1]).sum())
    both = pd.DataFrame({"a": d["pair_uid"].map(a), "b": d["pair_uid"].map(b)})
    cost = {}
    for run in RUNS:
        i = info[(info["run"] == run) & info["pair_uid"].isin(d["pair_uid"])]
        tokens = pd.to_numeric(i["tokens"], errors="coerce")
        cost[run] = {"pages_per_pair": round(float(i["pages_opened"].mean()), 3),
                     "pairs_without_pages": st.share((i["pages_opened"] == 0).sum(), len(i)),
                     "median_tokens": float(tokens.median()), "mean_tokens": round(float(tokens.mean()), 1),
                     "median_seconds": float(pd.to_numeric(i["seconds"], errors="coerce").median()),
                     "verdicts": {v: int((i["verdict"] == v).sum()) for v in st.VERDICTS}}
    return {"n_decisive": len(dec), "accuracy_difference": diff, "only_criteria_right": only[0],
            "only_original_right": only[1], "mcnemar_p": float(f"{st.mcnemar_exact(*only):.4g}"),
            "same_verdict": st.share((both["a"] == both["b"]).sum(), len(both)), "cost": cost}


def subgroups(d, info):
    """Share of Same/Different pairs the main run gets right, by group (Wilson intervals)."""
    d = d[d["final_label"].isin(["Same", "Different"])].merge(info[info["run"] == MAIN], on="pair_uid")
    right = d["verdict"] == d["final_label"]
    pages = np.select([d["pages_opened"] == 0, d["pages_failed"] == 0], ["No page opened", "All pages read"],
                      "At least one failed")
    groupings = {
        "confidence": d["confidence"].replace("", "No verdict"),
        "criterion": d["criterion"].astype(str).replace("", "None"),
        "pages": pd.Series(pages, index=d.index),
        "missing_link": d["missing_link"].map({False: "Both have a link", True: "Link missing"}),
        "galaxy": d["galaxy"].map({False: "No Galaxy record", True: "Galaxy record"}),
        "flagged": d["flagged"].map({False: "Not flagged", True: "Possible fork or rewrite"}),
        "resolution": d["resolution"],
    }
    out = {}
    for name, key in groupings.items():
        out[name] = {}
        for value in sorted(key.unique()):
            g = key == value
            diff, same = g & (d["final_label"] == "Different"), g & (d["final_label"] == "Same")
            out[name][value] = {"correct": st.share(right[g].sum(), g.sum())}
            if name == "criterion":   # the criterion fixes the verdict, so error rates by label say nothing
                continue
            out[name][value] |= {
                "false_same": st.share((d["verdict"][diff] == "Same").sum(), diff.sum()),
                "false_different": st.share((d["verdict"][same] == "Different").sum(), same.sum())}
    return out


def distribution(d, verdict):
    v = d["pair_uid"].map(verdict)
    return {"n": len(d), **{k: st.share((v == k).sum(), len(d)) for k in st.VERDICTS}}


def confidence_by_label(pairs, info):
    """Exploratory, added after scoring: how sure the main run is where people were not."""
    d = pairs.merge(info[info["run"] == MAIN], on="pair_uid")
    key = d["final_label"].replace("", "Unresolved")
    return {k: st.share((g["confidence"] == "High").sum(), len(g)) for k, g in d.groupby(key)}


def analyse(pairs, r3, info, n_boot):
    pairs = pairs[~pairs["tuning"]].reset_index(drop=True)
    r3 = r3[r3["pair_uid"].isin(pairs["pair_uid"])]
    verdicts = {run: g.set_index("pair_uid")["verdict"].to_dict() for run, g in info.groupby("run")}
    labelled = pairs[pairs["final_label"] != ""].reset_index(drop=True)
    unresolved = pairs[pairs["final_label"] == ""]
    predictors = {**verdicts, "always_same": dict.fromkeys(pairs["pair_uid"], "Same"),
                  "shared_url": pairs.set_index("pair_uid")["shared_url_baseline"].to_dict()}
    main = verdicts[MAIN]
    earlier = pairs[pairs["label_before_round3"] != ""].reset_index(drop=True)
    unflagged = labelled[labelled["ignore_bucket"] == ""].reset_index(drop=True)
    return {
        "data": {"pairs": len(pairs), "conflict_blocks": pairs["conflict_id"].nunique(),
                 "labelled": len(labelled), "unresolved": len(unresolved),
                 "final_labels": {l: int((labelled["final_label"] == l).sum()) for l in st.LABELS},
                 "single_annotator": int((labelled["resolution"] == "round1_confident").sum()),
                 "round3_pairs": r3["pair_uid"].nunique(), "annotators": r3["annotator"].nunique()},
        "round3": {run: round3(pairs, r3, verdicts[run], n_boot) for run in RUNS},
        "accuracy": {name: accuracy(labelled, v, n_boot) for name, v in predictors.items()},
        "prompts": compare_runs(labelled, verdicts, info, n_boot),
        "subgroups": subgroups(labelled, info),
        "unclear_pairs": {run: distribution(labelled[labelled["final_label"] == "Unclear"], verdicts[run])
                          for run in RUNS},
        "unresolved_pairs": {run: distribution(unresolved, verdicts[run]) for run in RUNS},
        "high_confidence_by_label": confidence_by_label(pairs, info),
        "sensitivity": {
            # Added after scoring: see the change log in ANALYSIS_PLAN.md.
            "without_reviewed_pairs": {
                "n_removed": int(pairs["reviewed"].sum()),
                "accuracy": accuracy(labelled[~labelled["reviewed"]].reset_index(drop=True), main, n_boot),
                "round3": round3(pairs, r3[~r3["pair_uid"].isin(pairs.loc[pairs["reviewed"], "pair_uid"])],
                                 main, n_boot)["three_label"]},
            "without_ignore_bucket": accuracy(unflagged, main, n_boot),
            "labels_before_round3": accuracy(earlier, main, n_boot, "label_before_round3")},
        "bootstrap": {"n": n_boot, "seed": st.SEED},
    }


# --- Tables --------------------------------------------------------------------------------------

def pct(e):
    if e["value"] is None:
        return "-"
    return f"{100 * e['value']:.1f} ({100 * e['ci95'][0]:.1f}, {100 * e['ci95'][1]:.1f})"


def dec(e):
    if e["value"] is None:
        return "-"
    return f"{e['value']:.2f} ({e['ci95'][0]:.2f}, {e['ci95'][1]:.2f})"


def frac(s):
    return "" if not s or not s["n"] else f"{100 * s['share']:.1f} ({100 * s['ci95'][0]:.1f}, {100 * s['ci95'][1]:.1f})"


NAMES = {"criteria": "Agent, with guide", "original": "Agent, without guide",
         "always_same": "Always Same", "shared_url": "Shared URL"}


def tables(r):
    rows = []
    for run in RUNS:
        for t, text in (("three_label", "Same / Different / Unclear"), ("unclear_out", "Same / Different only")):
            x = r["round3"][run][t]
            rows.append({"Run": NAMES[run], "Labels": text, "Pairs": x["n_pairs"], "Agent (%)": pct(x["agent"]),
                         "Annotators (%)": pct(x["annotators"]), "Difference (points)": pct(x["difference"])})
    yield "round3_agreement", "Round 3: match rate with the annotators.", pd.DataFrame(rows)
    rows = []
    for name, a in r["accuracy"].items():
        x = a["decisive"]
        rows.append({"Method": NAMES[name], "Accuracy": pct(x["accuracy"]), "Coverage": pct(x["coverage"]),
                     "Precision Same": pct(x["precision_same"]), "Recall Same": pct(x["recall_same"]),
                     "Precision Different": pct(x["precision_different"]),
                     "Recall Different": pct(x["recall_different"]), "False Same": pct(x["false_same"]),
                     "Macro F1": dec(x["macro_f1"]), "Alpha": dec(x["alpha"]), "AC1": dec(x["ac1"])})
    yield "accuracy", "Pairs with a final label of Same or Different.", pd.DataFrame(rows)
    p = r["prompts"]
    rows = [{"Measure": label, **{NAMES[run]: f(run) for run in RUNS}} for label, f in (
        ("Accuracy (%)", lambda k: pct(r["accuracy"][k]["decisive"]["accuracy"])),
        ("False Same (%)", lambda k: pct(r["accuracy"][k]["decisive"]["false_same"])),
        ("Only this prompt right (pairs)", lambda k: p[f"only_{k}_right"]),
        ("Pages opened per pair", lambda k: f"{p['cost'][k]['pages_per_pair']:.2f}"),
        ("Median tokens per pair", lambda k: f"{p['cost'][k]['median_tokens']:,.0f}"),
        ("Unclear verdicts", lambda k: p["cost"][k]["verdicts"]["Unclear"]),
        ("No verdict", lambda k: p["cost"][k]["verdicts"]["No verdict"]))]
    yield "prompts", "The two prompts on the same labelled pairs.", pd.DataFrame(rows)
    rows = [{"Group": g, "Value": v, "Pairs": x["correct"]["n"], "Correct (%)": frac(x["correct"]),
             "False Same (%)": frac(x.get("false_same")),
             "False Different (%)": frac(x.get("false_different"))}
            for g, values in r["subgroups"].items() for v, x in values.items()]
    yield "subgroups", "Main run by group, with Wilson intervals.", pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input", type=Path, default=HERE / "input")
    parser.add_argument("--output", type=Path, default=HERE / "output")
    parser.add_argument("--n-boot", type=int, default=10000)
    args = parser.parse_args()
    pairs, r3, info = load(args.input)
    reproduced = check_paper(r3)
    results = analyse(pairs, r3, info, args.n_boot)
    results["annotation_paper_check"] = reproduced
    (args.output / "tables").mkdir(parents=True, exist_ok=True)
    (args.output / "results.json").write_text(json.dumps(results, indent=1, allow_nan=False) + "\n")
    for name, caption, df in tables(results):
        df.to_csv(args.output / f"tables/{name}.csv", index=False)
        tex = df.to_latex(index=False, escape=True, caption=caption, label=f"tab:agent_{name}", position="t")
        (args.output / f"tables/{name}.tex").write_text(tex)
    print(f"results.json and 4 tables -> {args.output}")


if __name__ == "__main__":
    main()
