# Analysis plan: can the agent replace a curator?

Status: **settled 2026-12-29**, before any comparison of agent verdicts with the human labels.
Sections 1 to 10 are the draft of 2026-12-22, kept for the record. **Where they differ from section 0, section 0 applies.**

## 0. Final analysis (2026-12-29)

Implemented in `analysis/`. Agent verdicts had not been compared with human labels when this section was written.

- **Main agent run:** `curator_matched_v2_criteria`. Its prompt holds the guide that annotators were given before each round, so it is the condition closest to theirs. `curator_matched_v2` is a secondary comparison. The criteria prompt was written on 2026-12-28, after round 3 labels existed.
- **No pass/fail.** No margin, no limit on false `same` verdicts, and no replacement claim. Estimates and 95% intervals only. Sections 1, 3, 4 and 8 no longer define success.
- **Reference labels:** `consolidated_final/annotators_only/final_labels.csv`, in which a round 3 majority replaces earlier labels. Without the 16 tuning pairs: 1,004 labelled (577 Same, 375 Different, 52 Unclear) and 104 unresolved. The older `consolidated/` labels are a sensitivity check.
- **Main comparison:** on the 168 round 3 pairs, the agent's match rate with the annotators minus their match rate with each other. Reported for three labels, and for Same/Different only (dropping every `Unclear`, whether from an annotator or the agent).
- **Intervals:** 10,000 bootstrap resamples of conflict blocks, seed 42. Subgroups use Wilson intervals, because some are small. The main comparison is repeated resampling annotators too, and leaving out each annotator in turn.
- **Budget-exhausted pairs** never count as a match.
- **Baselines:** always `same`; and `same` if the two records share a normalised URL, otherwise `different` (`analysis/build_inputs.py`).
- **Added:** how often the agent, and the third annotator, match two annotators who agree (the measure in the annotation paper); a paired comparison of the two prompts.
- **Dropped:** the alternative annotator test (needs a threshold), consistency across three runs (runs 2 and 3 were not made), and the blind error review (section 7).
- **Not pre-specified:** anything the final text marks as exploratory.

## 1. Question and claim

**Claim to test:** on random pairs, the agent agrees with curators no worse than curators agree with each other, within a margin fixed in advance, and without an unacceptable rate of false `same` verdicts.

The claim covers this task (same / different / unclear), this kind of metadata pair, and this agent configuration. It does not cover other models, prompts or retrieval conditions.

## 2. Data

| Set | Pairs | Use |
|---|---|---|
| Round 3, tuning pairs removed | 168 (of 170) | **Main test.** Random pairs, 3 new curators each |
| Final labels, tuning pairs removed | 982 labelled of 1,108 | Supporting accuracy |
| of which Same / Different | 943 (569 / 374) | Two-class accuracy |
| Unresolved after round 2 | 126 | Described, never scored |

- The 16 tuning pairs are excluded from every analysis. Two are in round 3: `crass/*` and `cruxtoolkit/*`.
- 822 of the 982 final labels come from a single round 1 curator, so they are a reference, not a gold standard.
- The 8 pairs with an `ignore_bucket` tag stay in; results are repeated without them.
- A round 3 pair needs at least two curator answers to be used. Missing answers are reported.

**Agent.** Condition `curator_matched_v2`, model `glm5.3-fp8`, limits of 15 requests and 12 tool calls. The configuration is the `fingerprint` in `results/experiment/curator_matched_v2/manifest.json`. **Run 1 is the agent for all main results.** Runs 2 and 3 are used only for consistency (section 6).

## 3. Main test: agent vs. an average curator

For each round 3 pair:

- **Agent score:** share of the pair's curators whose label equals the agent's verdict.
- **Curator score:** share of curator-curator comparisons with equal labels. This is the same as leaving each curator out in turn, comparing them with the others, and averaging.
- **Difference** = agent score - curator score.

The estimate is the mean difference over pairs, with a 95% bootstrap interval (10,000 resamples of pairs, seed 42).

**Success:** the lower limit of the interval is above **-5 percentage points** **[DECIDE]**.

| Interval | Conclusion |
|---|---|
| Entirely above the margin | No worse than an average curator |
| Contains the margin | Inconclusive; not evidence of equivalence |
| Entirely below the margin | Worse than an average curator |

**Label rules.** All three labels count, and a match means the same label. An agent `unclear` therefore matches only a curator's `Unclear`. A budget-exhausted pair never matches.

**Curators are not independent across pairs.** Each labels 31 or 32 of the 170 pairs, so the analysis is repeated resampling curators as well as pairs.

### Expected precision

`power_simulation.py` simulates this test. Hard pairs use round 2's agreement (166 of 294, 56%). Agreement on the other pairs is unknown, so it is varied from 80% to 95%.

Chance of passing, across those assumptions:

| Pairs | Agent truly equal, margin -5 | Agent truly equal, margin -10 | Agent truly 5 points worse, margin -10 |
|---|---|---|---|
| **168** | **54-75%** | 97-100% | 45-55% |
| 300 | 76-93% | about 100% | 66-77% |
| 500 | 93-99% | about 100% | 86-92% |

If the agent is somewhat better than an average curator (2 to 3.5 points), 168 pairs give about a 96% chance of passing at -5.

So -5 is a meaningful margin, but 168 pairs may be inconclusive for an agent that is only equal. A -10 margin would often pass an agent that is really 5 points worse.
**[DECIDE]** Recommended: keep -5 and extend round 3 to about 300 random pairs. If that is not possible, keep -5 and accept the risk of an inconclusive result. Do not widen the margin after seeing results. Any extension must be decided before scoring.

### Secondary: alternative annotator test

Calderon, Reichart and Dror, *The Alternative Annotator Test for LLM-as-a-Judge* (arXiv:2501.10970). For each curator, test whether the agent aligns with the other curators at least as well as that curator does, allowing a benefit epsilon for the agent's lower cost. Use paired t-tests (Wilcoxon signed-rank below 30 pairs) with Benjamini-Yekutieli correction at 0.05. The agent passes if it wins against at least half of the curators.

- **[DECIDE]** epsilon. Check the authors' guidance in Appendix B.1 of the paper first.
- With about 30 pairs per curator, individual tests have little power, so this supports the main test and does not replace it.

## 4. Safety check: false `same` verdicts

A false `same` could merge two different tools, so good overall agreement is not enough.

- **Measure:** share of the 374 `Different` pairs where the agent says `same`, with a 95% interval.
- **Limit:** the upper end must be below **10%** **[DECIDE]**. With 374 pairs that means observing about 7% or less.
- **Curator comparison:** in round 3, for pairs where the other two curators both say `Different`, compare how often the agent and the left-out curator say `Same`. This is descriptive, because there will be few such pairs.

**Replacement is supported only if the main test and this check both pass.**

## 5. Accuracy against the final labels

- 3x3 confusion matrix on 982 pairs, plus a "no verdict" column for budget-exhausted pairs.
- On the 943 Same/Different pairs: macro-F1, and precision and recall for each class.
- An agent `unclear` or budget-exhausted pair counts as a missed pair (lower recall). Coverage, and accuracy on answered pairs only, are reported next to it.
- Krippendorff's alpha and Gwet's AC1 between agent and final label, using `metrics.py` from the annotation repository.
- Results split by `round1_confident` and `round2_consensus`.
- Baselines: always `same`, and a name/URL rule written before scoring.
- Intervals: bootstrap by `conflict_id`, since some conflicts have several pairs.

## 6. Supporting analyses

1. **Label quality.** For the 117 round 3 pairs with a single-curator label, how often the round 3 majority disagrees with it.
2. **Consistency.** Share of pairs with the same verdict in all three runs, and alpha across runs. The majority of three is reported as exploratory.
3. **Confidence.** Accuracy and coverage at `high`, `medium` and `low`. This informs the fallback in section 8.
4. **Evidence access.** Accuracy for pairs with and without failed pages. This is an association only: dead links may also mark harder pairs.
5. **Unresolved pairs.** Distribution of agent verdicts on the 126 pairs.

Section 6 is descriptive and has no pass/fail criterion.

## 7. Blind error review

1. Take all agent/label disagreements among the 943 pairs, or a random 100 if there are more, plus 50 random agreements.
2. Two curators label every pair from the original panel, without seeing any earlier answer or knowing which pairs were disputed.
3. Only then are the agent's and the reference answers revealed. For each disagreement, reviewers assign a cause: agent error, label error, missing evidence, or ambiguous.
4. Report how many labels would change among disagreements **and** agreements. The scores in section 5 are not replaced by corrected ones.

## 8. How the result will be used

| Main test | False `same` check | Conclusion |
|---|---|---|
| Pass | Pass | Supports replacing a curator for this task |
| Pass | Fail | Not for unsupervised use; curators check `same` verdicts |
| Inconclusive | Any | No replacement claim; collect more round 3 pairs in a new, pre-planned study |
| Fail | Any | Not a replacement |

**Fallback:** if replacement is not supported, assess partial replacement, where the agent decides high-confidence pairs and curators the rest. A threshold chosen on this data is exploratory and needs new pairs to confirm.

## 9. Protecting the comparison

- Round 3 curators must not see agent verdicts before finishing. This includes project members who also annotate: do not open `pair_*.json` or `run.log`.
- The agent, prompt and code stay frozen until the main test is done.
- No agent verdict is compared with a label until the **[DECIDE]** items are settled and this file is committed.

**Already known when this was written:** run 1's total counts of verdicts and confidence, a few individual verdicts seen in logs while monitoring the run, all round 1 and 2 labels, and results on the 16 tuning pairs.

## 10. Known deviations and limits

- Run 1 was completed over several restarts because of provider errors. During the run, `provider.py` was changed to bypass Gepeto's reply cache and to retry "Model not found". Prompts, pages and limits did not change. `provider.py` is not in the fingerprint, and the code was uncommitted (`git_dirty: true`).
- Runs 2 and 3 must use the cache bypass, or they could return copies of run 1's replies.
- Pages were loaded live, so agent and curators may have seen different versions of a page.
- Some round 3 pairs were seen in earlier rounds, but by other curators.

## Before scoring

- [x] Settle the **[DECIDE]** items (section 0)
- [x] Commit this plan and the analysis code (the agent code is still uncommitted; its hashes are in each run's `manifest.json`)
- [x] Collect all round 3 annotations
- [x] Write the analysis script and test it on made-up labels

## Change log

| Date | Change | Reason |
|---|---|---|
| 2026-12-22 | First draft | |
| 2026-12-29 | Section 0 added: new main run, no pass/fail, updated labels, tests dropped and added | Decisions by the study lead before scoring (commit 5168f3a) |
| 2026-12-29, **after scoring** | Exploratory additions: agent confidence on `Unclear` and unresolved pairs; results without the 9 pairs in `manual_adjudications.json`. Error rates by criterion removed (the criterion fixes the verdict). Wording, labels and figure layout | The rewrite rule in the prompt follows wording written on 2026-12-23 while reviewing those pairs. No planned measure changed |
