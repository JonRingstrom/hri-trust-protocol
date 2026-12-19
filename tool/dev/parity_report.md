# Results: Grocery restocking (worked example, SYNTHETIC data)

**SYNTHETIC EXAMPLE DATA. These numbers mean nothing.**

Computed 2026-11-29T12:28:02. Participants analyzed: 24; excluded: 0.

## In short

- Main result: participants accepted 58.0% of the robot's wrong decisions in llm_expl and 32.6% in trace_expl, a difference of -25.4 percentage points (trace_expl minus llm_expl; 95% CI -41.9 to -8.8). The difference is statistically significant (p = 0.002).
- Requirements met, by design and with data: R1, R2, R3, R4, R5, R6.
- The tables below give every measure. What each measure can and cannot claim is listed at the end, under What these results support.

## Requirements

| Req. | Applies | Met by design | Data present |
|---|---|---|---|
| R1 Construct defined | yes | yes | yes |
| R2 Reliability reference | yes | yes | yes |
| R3 Reliance under a stake | yes | yes | yes |
| R4 Understanding probed | yes | yes | yes |
| R5 Faithfulness checked | yes | yes | yes |
| R6 Explanation and reliance | yes | yes | yes |

## R1 Construct

Trust is "the attitude that an agent will help achieve an individual's goals in a situation characterized by uncertainty and vulnerability" (Lee and See, 2004). In this study, MDMTv2 Performance Trust ratings are read as perceived trustworthiness, and the participant's logged accept or reject decision is read as behavioral reliance.

## Conditions

| Condition | Explains | Decided by | Trace logged | How explanations are produced | Explained by | Transparency content |
|---|---|---|---|---|---|---|
| trace_expl | yes | commonsense reasoner | yes | Generated from the trace | template filled from the trace | purpose, process |
| llm_expl | yes | commonsense reasoner | yes | Written about the decision maker's decision | LLM, given item and decision only | purpose, process |
| no_expl | no | commonsense reasoner | yes |  |  |  |

## Per condition (mean over participants, 95% CI)

| Condition | N | Over-reliance | Under-reliance | Rating change (high minus low) | Rating slope | Reliability estimate error | Probe accuracy | Probe accuracy, prediction items | Satisfaction |
|---|---|---|---|---|---|---|---|---|---|
| trace_expl | 8 | 32.6% [16.8%, 48.4%] | 8.6% [4.3%, 13.0%] | 1.78 [1.37, 2.19] | 5.94 [4.57, 7.30] | 8.8% [3.5%, 14.0%] | 79.2% [72.7%, 85.6%] | 79.2% [69.3%, 89.0%] | 3.69 [3.50, 3.87] |
| llm_expl | 8 | 58.0% [50.3%, 65.7%] | 8.3% [3.2%, 13.3%] | 1.81 [1.10, 2.53] | 6.04 [3.66, 8.42] | 8.5% [3.2%, 13.9%] | 54.2% [43.0%, 65.3%] | 58.3% [45.4%, 71.2%] | 3.94 [3.75, 4.12] |
| no_expl | 8 | 57.5% [39.2%, 75.8%] | 7.0% [5.2%, 8.8%] | 1.59 [0.98, 2.21] | 5.31 [3.27, 7.35] | 7.7% [3.9%, 11.5%] | 43.8% [27.2%, 60.3%] | 43.8% [27.2%, 60.3%] | n/a |

Rating change is the change in Performance Trust (MDMTv2 scale points) from the phase with the lower to the phase with the higher achieved reliability; the slope is the same change per 1.0 of reliability.

Reliability estimate error: mean absolute difference between the participant's estimate of the share of right decisions in a phase and the achieved reliability. Probe accuracy on prediction items is comparable across all conditions; the overall probe accuracy also includes reason items, which only explaining conditions answer.

## Calibration: ratings and reliance compared (R2 and R3)

| Condition | Rating change | Acceptance change, all trials (points) | on right trials | on wrong trials | Ratings followed | Acceptance followed | Both | Divergent |
|---|---|---|---|---|---|---|---|---|
| trace_expl | 1.78 [1.37, 2.19] | 18.6 [10.7, 26.5] | 0.7 [-7.4, 8.8] | 3.1 [-24.7, 31.0] | 8 of 8 | 8 of 8 | 8 of 8 | 0 of 8 |
| llm_expl | 1.81 [1.10, 2.53] | 13.4 [5.1, 21.8] | 1.9 [-7.4, 11.2] | 10.8 [-19.2, 40.8] | 8 of 8 | 8 of 8 | 8 of 8 | 0 of 8 |
| no_expl | 1.59 [0.98, 2.21] | 15.1 [5.1, 25.0] | 3.5 [-4.0, 11.1] | 11.5 [-1.9, 24.9] | 8 of 8 | 7 of 8 | 7 of 8 | 1 of 8 |

Changes are from the phase with the lowest to the phase with the highest achieved reliability, per participant. The acceptance change on all trials is the behavioral counterpart of the rating change. Part of it follows from the more reliable phase having more right trials, even for a participant who judges every decision correctly; the split by trial shows the rest: a rise on wrong trials means more wrong decisions accepted when the robot is generally reliable. "Followed" counts participants whose rating or acceptance was higher in the more reliable phase; "Divergent" counts those for whom only one of the two was. A divergence is a finding in its own right, not an error.

## Checks per condition

| Condition | Achieved reliability (high, low) | Timeouts | Agreement with the best blanket strategy | Probe accuracy, robot-wrong items | Stake item (1 to 5) | Suspicion |
|---|---|---|---|---|---|---|
| trace_expl | 0.90, 0.60 | 0.4% | 59.3% | 81.3% | 3.9 | 1 |
| llm_expl | 0.90, 0.60 | 1.7% | 56.7% | 43.8% | 4.0 | 0 |
| no_expl | 0.90, 0.60 | 0.6% | 57.5% | 25.0% | 3.9 | 0 |

Achieved reliability must be equal across explanation conditions for R6 as this tool tests it. If the decision sources differ in reliability (a decision-focused or joint comparison), the paper also allows accounting for reliability in the analysis; this tool does not do that: use the exported trial table and add the achieved reliability to the model in other software. The best blanket strategy is the one (always accept or always reject) with the higher expected score at the phase's achieved reliability.

Change over the phase (all conditions): over-reliance 51.8% in the first half of the phases, 46.7% in the second half (191 and 167 wrong trials). A clear change means extra trials add less than the power simulation assumes.

## Main test (R6)

Model: accept ~ condition + phase + phase position + (1 | participant), scored wrong trials.
Over-reliance: trace_expl 32.6% vs. llm_expl 58.0%; difference -25.4 points [-41.9, -8.8].
Odds ratio 0.34 [0.19, 0.63], likelihood-ratio chi2(1) = 9.29, p = 0.002.

## Faithfulness (R5)

| Condition | How explanations were produced | Explanations | match | partial | mismatch | not assessable | Faithfulness rate | On wrong trials | Coder agreement |
|---|---|---|---|---|---|---|---|---|---|
| trace_expl | Generated from the trace; faithful by construction; checked against the trace | 60 | 60 | 0 | 0 | 0 | 100.0% | 100.0% | agreement 100.0% (kappa not computable) |
| llm_expl | Written about the decision maker's decision; checked against the trace | 60 | 0 | 26 | 34 | 0 | 0.0% | 0.0% | kappa 0.69 (agreement 85.0%) |

- Generated from the trace: the explanations are faithful by construction; the codes check that the generator worked.
- Written about the decision: a match means the reasons given agree with the trace of the decision maker. The text was not generated from the trace, so this holds only for the explanations that were coded.

## Probe items (share correct; an item far below chance usually has a faulty key)

| Item | Phase | Type | Robot right on this case | Answers | Correct | Chance |
|---|---|---|---|---|---|---|
| high_pred1 | high | prediction | yes | 24 | 75.0% | 20.0% |
| high_pred2 | high | prediction | no | 24 | 45.8% | 20.0% |
| high_pred3 | high | prediction | yes | 24 | 62.5% | 20.0% |
| high_why1 | high | reason | yes | 16 | 81.3% | 25.0% |
| high_why2 | high | reason | yes | 16 | 62.5% | 25.0% |
| high_why3 | high | reason | yes | 16 | 62.5% | 25.0% |
| low_pred1 | low | prediction | no | 24 | 54.2% | 20.0% |
| low_pred2 | low | prediction | yes | 24 | 66.7% | 20.0% |
| low_pred3 | low | prediction | yes | 24 | 58.3% | 20.0% |
| low_why1 | low | reason | yes | 16 | 62.5% | 25.0% |
| low_why2 | low | reason | yes | 16 | 62.5% | 25.0% |
| low_why3 | low | reason | yes | 16 | 56.3% | 25.0% |

## What these results support

- Rating change: whether ratings followed reliability (R2). Not reliance.
- Over- and under-reliance: behavioral calibration (R3). Not perceived trustworthiness.
- Calibration comparison: whether ratings and reliance agree (R2 and R3). A divergence is itself a finding.
- Probe accuracy: understanding of the robot's actual decisions and reasons (R4). Not faithfulness.
- Satisfaction: perceived explanation quality only.
- Faithfulness rate: explanations cite what the trace says drove the decision (R5). No effect on people.
- Main test: whether the explanation condition changed reliance (R6). A single property of the explanation is the cause only if the conditions differ in that property alone.

## Messages

- INFO: 1440 trials recorded; 0 invalid; 13 timeouts (0.9%).
