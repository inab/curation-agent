#!/usr/bin/env python3
"""
Write analysis/output/agent_vs_human.md: Methods and Results for the agent vs. human comparison.

Every result comes from results.json. Edit the wording here, not in the output file.

    uv run --group analysis python analysis/write_draft.py
"""
import argparse
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def pct(e, d=0):
    return f"{100 * e['value']:.{d}f}% (95% CI {100 * e['ci95'][0]:.{d}f}% to {100 * e['ci95'][1]:.{d}f}%)"


def points(e, key="ci95"):
    lo, hi = e[key]
    return f"{100 * e['value']:+.1f} percentage points (95% CI {100 * lo:+.1f} to {100 * hi:+.1f})"


def num(e):
    return f"{e['value']:.2f} (95% CI {e['ci95'][0]:.2f} to {e['ci95'][1]:.2f})"


def sh(s, d=0):
    if not s["n"]:
        return "0 of 0"
    return (f"{s['k']} of {s['n']} ({100 * s['share']:.{d}f}%, 95% CI {100 * s['ci95'][0]:.{d}f}% to "
            f"{100 * s['ci95'][1]:.{d}f}%)")


def draft(r):
    d, x, o = r["data"], r["round3"]["criteria"], r["round3"]["original"]
    t3, t2, y = x["three_label"], x["unclear_out"], x["yardstick"]
    acc, p, g = r["accuracy"], r["prompts"], r["subgroups"]
    a, orig, url, same = (acc[k]["decisive"] for k in ("criteria", "original", "shared_url", "always_same"))
    unc, unr = r["unclear_pairs"]["criteria"], r["unresolved_pairs"]["criteria"]
    sens = r["sensitivity"]
    cost, rev, hi = p["cost"], sens["without_reviewed_pairs"], r["high_confidence_by_label"]
    ag, th = y["all"], y["decisive"]
    n_unc = ag["n_comparisons"] - th["n_comparisons"]
    return f"""# Agent vs. human curation: Methods and Results (draft)

## Methods

### Agent and conditions

The agent (model glm5.3-fp8, at most 15 model requests and 12 tool calls per pair) received the same panel as the annotators and could open only links visible in it or on pages it had already opened. It answered *Same*, *Different* or *Unclear*, with a confidence level. In the main condition its prompt contained the annotation guide that the annotators had been given. A second run used our earlier prompt, without the guide. Each prompt was run once on every pair.

### Pairs and human labels

We excluded the 16 pairs used to develop the agent, leaving {d['pairs']:,} pairs in {d['conflict_blocks']:,} conflict blocks. Of these, {d['labelled']:,} have a final human label ({d['final_labels']['Same']} *Same*, {d['final_labels']['Different']} *Different*, {d['final_labels']['Unclear']} *Unclear*) and {d['unresolved']} remain unresolved. Most final labels ({d['single_annotator']}) come from a single confident annotator. The random sample of round 3, in which three annotators labelled each pair, contributes {d['round3_pairs']} pairs.

### Comparison with annotators

On the round 3 pairs, we compared how often the agent matched each annotator with how often the annotators matched each other. For each pair, the agent's score is the share of its annotators who gave the agent's verdict, and the annotators' score is the share of annotator pairs who agreed. We report the mean difference on all three labels, and again after removing every *Unclear*, from annotators and agent alike. We also took the comparisons in which two annotators agreed, and measured how often the third annotator and the agent matched them.

### Accuracy against final labels

On pairs with a final label of *Same* or *Different*, we report accuracy, precision, recall, macro-F1, Krippendorff's α and Gwet's AC1. An *Unclear* verdict, or no verdict because the agent reached its limits, counts as incorrect. α and AC1 use only pairs that the agent answered *Same* or *Different*. We compared the agent with two baselines: always *Same*, and *Same* if the two records share a URL. The two prompts were compared with an exact McNemar test.

### Intervals

Intervals are 95% percentile intervals from {r['bootstrap']['n']:,} bootstrap resamples of conflict blocks. Counts within subgroups have Wilson intervals. We set no threshold for success. The analysis was fixed before any verdict was compared with a human label. The choice of the prompt with the guide as the main condition was made after the human labels were complete, but before that comparison. Two additions made after scoring are marked as exploratory.

## Results

### Agreement with annotators

On all three labels, the agent matched an annotator in {pct(t3['agent'])} of cases, and annotators matched each other in {pct(t3['annotators'])}: a difference of {points(t3['difference'])}. Without *Unclear*, the figures were {pct(t2['agent'])} and {pct(t2['annotators'])} on {t2['n_pairs']} pairs, a difference of {points(t2['difference'])} (Figure 1A, Table 1).

Resampling annotators as well as pairs gave intervals of {100 * t3['difference']['ci95_annotators_too'][0]:+.1f} to {100 * t3['difference']['ci95_annotators_too'][1]:+.1f} points for three labels and {100 * t2['difference']['ci95_annotators_too'][0]:+.1f} to {100 * t2['difference']['ci95_annotators_too'][1]:+.1f} without *Unclear*. Leaving out each annotator in turn moved the three-label difference between {100 * t3['difference']['leave_one_annotator_out'][0]:+.1f} and {100 * t3['difference']['leave_one_annotator_out'][1]:+.1f} points.

Where two annotators agreed ({y['all']['n_comparisons']} comparisons), the agent matched them in {pct(y['all']['agent_match'])} and the third annotator in {pct(y['all']['annotator_match'])}. The agent gave the opposite label in {pct(y['all']['agent_opposite'])} and the third annotator in {pct(y['all']['annotator_opposite'])} (Figure 1B).

### Accuracy

The agent gave the final label in {pct(a['accuracy'])} of the {acc['criteria']['n_decisive']} pairs labelled *Same* or *Different*, with a macro-F1 of {num(a['macro_f1'])} and α of {num(a['alpha'])} (Figure 2, Table 2). For comparison, the shared-URL baseline reached {pct(url['accuracy'])} and always answering *Same* {pct(same['accuracy'])}.

### Direction of the errors

The agent called {pct(a['false_same'], 1)} of *Different* pairs *Same*, and {pct(a['false_different'], 1)} of *Same* pairs *Different* (Figure 3). In round 3, where two annotators agreed on *Different*, the agent answered *Same* in {pct(y['different']['agent_opposite'], 1)} and the third annotator in {pct(y['different']['annotator_opposite'], 1)}.

### *Unclear* and unresolved pairs

The agent answered *Unclear* for {t3['agent_verdicts']['Unclear']} of the {d['round3_pairs']} round 3 pairs, whereas {100 * x['label_shares']['Unclear']:.0f}% of the annotators' labels were *Unclear*. Of the {unc['n']} pairs with a final label of *Unclear*, it called {unc['Same']['k']} *Same* and {unc['Different']['k']} *Different*. Of the {unr['n']} unresolved pairs, it called {unr['Same']['k']} *Same* and {unr['Different']['k']} *Different*. The verdicts on unresolved pairs cannot be scored. In round 3, annotators agreed on *Unclear* in {n_unc} comparisons, and the agent never abstained on these pairs.

In an exploratory check, the agent reported high confidence for {sh(hi["Unclear"])} pairs labelled *Unclear* and {sh(hi["Unresolved"])} unresolved pairs, compared with {sh(hi["Same"])} pairs labelled *Same* and {sh(hi["Different"])} pairs labelled *Different*.

### Effect of the guide

Without the guide, accuracy was {pct(orig['accuracy'])}. The guide changed it by {points(p['accuracy_difference'])}: {p['only_criteria_right']} pairs were right only with the guide and {p['only_original_right']} only without it (exact McNemar p = {p['mcnemar_p']:.2g}). The two runs gave the same verdict on {sh(p['same_verdict'])}. The agent opened {cost['criteria']['pages_per_pair']:.1f} pages per pair with the guide and {cost['original']['pages_per_pair']:.1f} without it (Table 3).

### Where the agent was right

Accuracy was {sh(g['confidence']['High']['correct'])} when the agent reported high confidence and {sh(g['confidence']['Medium']['correct'])} at medium confidence. It was {sh(g['missing_link']['Both have a link']['correct'])} when both records had a link and {sh(g['missing_link']['Link missing']['correct'])} when one had none. For pairs flagged as possible forks or rewrites it was {sh(g['flagged']['Possible fork or rewrite']['correct'])}, against {sh(g['flagged']['Not flagged']['correct'])} for the rest (Figure 4, Table 4). These comparisons are descriptive.

### Sensitivity

Accuracy was {pct(sens['without_ignore_bucket']['decisive']['accuracy'])} without the pairs tagged for a possible pairing error, and {pct(sens['labels_before_round3']['decisive']['accuracy'])} against the labels as they stood before round 3. Without the guide, the three-label difference from the annotators was {points(o['three_label']['difference'])}.

In an exploratory check, we left out {rev['n_removed']} pairs that the study lead had reviewed when writing down the rule on rewritten tools. Accuracy was {pct(rev['accuracy']['decisive']['accuracy'])} and the three-label difference {points(rev['round3']['difference'])}.

### Limitations

- Most final labels come from one annotator, so some disagreements will be label errors rather than agent errors. We did not review disagreements blind.
- The study lead developed the agent and was also one of the annotators.
- The prompt with the guide was written after the round 3 labels were complete. Its rule on rewritten tools follows wording that the study lead wrote down while reviewing pairs on which annotators had disagreed.
- The agent almost never answered *Unclear*, so its verdicts do not show which pairs people could not settle. Its confidence was lower on those pairs, but still high for most of them.
- Pages were loaded live, months after some of the annotation, and may have changed.
- Each prompt was run once with one model, so we do not measure variation between runs.
- Annotators may have used knowledge or searches that the agent did not have.

## Figure captions

1. **Agreement in round 3.** (A) Match rate with an annotator, for the agent and for other annotators; n is the number of pairs. (B) Match rate with two annotators who agree, for the agent and for the third annotator; n is the number of comparisons. Bars show 95% bootstrap intervals.
2. **Agent verdicts by human final label** (prompt with the guide). Percentages are of each row. Unresolved pairs have no final label.
3. **Errors by direction**, for both prompts and the two baselines, with 95% bootstrap intervals.
4. **Agent accuracy by group** on pairs labelled *Same* or *Different*, with 95% Wilson intervals.

Tables 1 to 4: `tables/round3_agreement`, `tables/accuracy`, `tables/prompts`, `tables/subgroups`.
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, default=HERE / "output")
    args = parser.parse_args()
    r = json.loads((args.output / "results.json").read_text())
    path = args.output / "agent_vs_human.md"
    path.write_text(draft(r), encoding="utf-8")
    print(f"draft -> {path}")


if __name__ == "__main__":
    main()
