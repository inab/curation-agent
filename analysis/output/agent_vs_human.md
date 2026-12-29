# Agent vs. human curation: Methods and Results (draft)

## Methods

### Agent and conditions

The agent (model glm5.3-fp8, at most 15 model requests and 12 tool calls per pair) received the same panel as the annotators and could open only links visible in it or on pages it had already opened. It answered *Same*, *Different* or *Unclear*, with a confidence level. In the main condition its prompt contained the annotation guide that the annotators had been given. A second run used our earlier prompt, without the guide. Each prompt was run once on every pair.

### Pairs and human labels

We excluded the 16 pairs used to develop the agent, leaving 1,108 pairs in 1,058 conflict blocks. Of these, 1,004 have a final human label (577 *Same*, 375 *Different*, 52 *Unclear*) and 104 remain unresolved. Most final labels (705) come from a single confident annotator. The random sample of round 3, in which three annotators labelled each pair, contributes 168 pairs.

### Comparison with annotators

On the round 3 pairs, we compared how often the agent matched each annotator with how often the annotators matched each other. For each pair, the agent's score is the share of its annotators who gave the agent's verdict, and the annotators' score is the share of annotator pairs who agreed. We report the mean difference on all three labels, and again after removing every *Unclear*, from annotators and agent alike. We also took the comparisons in which two annotators agreed, and measured how often the third annotator and the agent matched them.

### Accuracy against final labels

On pairs with a final label of *Same* or *Different*, we report accuracy, precision, recall, macro-F1, Krippendorff's α and Gwet's AC1. An *Unclear* verdict, or no verdict because the agent reached its limits, counts as incorrect. α and AC1 use only pairs that the agent answered *Same* or *Different*. We compared the agent with two baselines: always *Same*, and *Same* if the two records share a URL. The two prompts were compared with an exact McNemar test.

### Intervals

Intervals are 95% percentile intervals from 10,000 bootstrap resamples of conflict blocks. Counts within subgroups have Wilson intervals. We set no threshold for success. The analysis was fixed before any verdict was compared with a human label. The choice of the prompt with the guide as the main condition was made after the human labels were complete, but before that comparison. Two additions made after scoring are marked as exploratory.

## Results

### Agreement with annotators

On all three labels, the agent matched an annotator in 78% (95% CI 73% to 83%) of cases, and annotators matched each other in 75% (95% CI 69% to 80%): a difference of +3.6 percentage points (95% CI -1.0 to +7.7). Without *Unclear*, the figures were 92% (95% CI 88% to 95%) and 89% (95% CI 85% to 93%) on 150 pairs, a difference of +2.4 percentage points (95% CI -0.7 to +5.3) (Figure 1A, Table 1).

Resampling annotators as well as pairs gave intervals of -5.1 to +11.9 points for three labels and -4.1 to +7.6 without *Unclear*. Leaving out each annotator in turn moved the three-label difference between +2.0 and +5.0 points.

Where two annotators agreed (376 comparisons), the agent matched them in 89% (95% CI 83% to 93%) and the third annotator in 85% (95% CI 80% to 88%). The agent gave the opposite label in 3% (95% CI 1% to 7%) and the third annotator in 5% (95% CI 3% to 7%) (Figure 1B).

### Accuracy

The agent gave the final label in 94% (95% CI 93% to 96%) of the 952 pairs labelled *Same* or *Different*, with a macro-F1 of 0.94 (95% CI 0.93 to 0.96) and α of 0.89 (95% CI 0.86 to 0.92) (Figure 2, Table 2). For comparison, the shared-URL baseline reached 45% (95% CI 42% to 48%) and always answering *Same* 61% (95% CI 57% to 64%).

### Direction of the errors

The agent called 6.9% (95% CI 4.5% to 9.6%) of *Different* pairs *Same*, and 4.3% (95% CI 2.7% to 6.1%) of *Same* pairs *Different* (Figure 3). In round 3, where two annotators agreed on *Different*, the agent answered *Same* in 1.3% (95% CI 0.0% to 3.5%) and the third annotator in 4.0% (95% CI 1.3% to 7.8%).

### *Unclear* and unresolved pairs

The agent answered *Unclear* for 0 of the 168 round 3 pairs, whereas 15% of the annotators' labels were *Unclear*. Of the 52 pairs with a final label of *Unclear*, it called 43 *Same* and 7 *Different*. Of the 104 unresolved pairs, it called 81 *Same* and 21 *Different*. The verdicts on unresolved pairs cannot be scored. In round 3, annotators agreed on *Unclear* in 30 comparisons, and the agent never abstained on these pairs.

In an exploratory check, the agent reported high confidence for 30 of 52 (58%, 95% CI 44% to 70%) pairs labelled *Unclear* and 68 of 104 (65%, 95% CI 56% to 74%) unresolved pairs, compared with 527 of 577 (91%, 95% CI 89% to 93%) pairs labelled *Same* and 349 of 375 (93%, 95% CI 90% to 95%) pairs labelled *Different*.

### Effect of the guide

Without the guide, accuracy was 94% (95% CI 92% to 95%). The guide changed it by +0.3 percentage points (95% CI -0.6 to +1.3): 12 pairs were right only with the guide and 9 only without it (exact McNemar p = 0.66). The two runs gave the same verdict on 973 of 1004 (97%, 95% CI 96% to 98%). The agent opened 1.5 pages per pair with the guide and 2.2 without it (Table 3).

### Where the agent was right

Accuracy was 842 of 876 (96%, 95% CI 95% to 97%) when the agent reported high confidence and 54 of 72 (75%, 95% CI 64% to 84%) at medium confidence. It was 839 of 891 (94%, 95% CI 92% to 96%) when both records had a link and 58 of 61 (95%, 95% CI 87% to 98%) when one had none. For pairs flagged as possible forks or rewrites it was 59 of 68 (87%, 95% CI 77% to 93%), against 838 of 884 (95%, 95% CI 93% to 96%) for the rest (Figure 4, Table 4). These comparisons are descriptive.

### Sensitivity

Accuracy was 94% (95% CI 93% to 96%) without the pairs tagged for a possible pairing error, and 94% (95% CI 92% to 95%) against the labels as they stood before round 3. Without the guide, the three-label difference from the annotators was +4.4 percentage points (95% CI +0.0 to +8.3).

In an exploratory check, we left out 9 pairs that the study lead had reviewed when writing down the rule on rewritten tools. Accuracy was 94% (95% CI 93% to 96%) and the three-label difference +3.1 percentage points (95% CI -1.7 to +7.4).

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
