# Preregistration: does decomposition plus Monte Carlo calibrate LLM uncertainty better than direct elicitation?

First written 2026-11-28, before any LLM forecast was collected (commit `0eaa42e`).

Amended 2026-11-29 after an independent review (`docs/REVIEW.md`), still before any LLM forecast was collected. No API call had been made. The only data anyone had looked at were the dataset's questions, annotated facts and stated answers. The amendments are listed at the end with their reasons; the text below is the plan as amended. The first version is in the git history.

Commit this file before the first confirmatory run. Any change after that is listed under "Deviations" with a date and a reason.

## Question

When an LLM estimates an uncertain quantity, does Verbalized Monte Carlo (decompose into inputs, elicit 5 quantiles per input with rank correlations, combine by simulation) produce better predictive distributions than eliciting 5 quantiles for the answer directly?

Prior work sets the bar. On Fermi-style problems, LLM intervals are badly overconfident, and split-conformal recalibration repairs coverage (Epstein et al., 2025). So the primary comparison is made **after** recalibration on both sides. Being less overconfident before recalibration is a weaker claim, because a two-parameter fix gives that to any method.

## Data

- Source: allenai/fermi realFP (Kalyan et al., 2021), raw JSON, commit `dfd4cee`.
- Stage-1 audit (`scripts/audit_fermi.py`): each annotated program is recomputed with units. Items are kept only if the stated answer agrees with its own program within a factor of 10 and the program has at least 2 facts. 837 of 867 items pass.
- Repeated questions: the 837 items contain 740 distinct questions, 76 of which occur in both the official train/val files and the official test file. Each question is kept once; the test copy is kept if there is one.
- Stage-2 audit (`data/label_audit_stage2.json`, protocol in `docs/LABEL_AUDIT.md`): every distinct question was read and its stated answer checked against a careful estimate. 185 questions are dropped as `bad_label` (wrong by 10x or more for a nameable reason) and 119 as `ill_posed` (no answer can be right). 91 are marked `suspect` and kept.
- Frozen items (`data/frozen_items.json`, checksum in the file): official train+val → calibration, official test → test. **110 calibration items and 326 test items. All are used; nothing is sampled.**
- Limitation: the stage-2 audit was done by one reviewer, a language model, from memory. Stated answers off by 2x to 10x remain.
- Contamination: the dataset is public since 2021 and is probably in the training data. A recalled answer helps the direct methods more than VMC. Two mitigations: (a) the exact-match probe in the report, split by how round the stated answer is, and (b) a holdout of questions written after the model's training cutoff (`--holdout`), analyzed separately with the same recalibration. No holdout set exists yet, so (b) is not part of the first run.

## Model and request settings

- Model `claude-sonnet-5-5` through the Anthropic Messages API, one user turn per call.
- Sampling: the API no longer accepts a `temperature` argument (SDK 2.14, API version 2026-10-21). Every call is one draw at the model's default sampling. There is no "T=0".
- Thinking and effort are left at the API defaults, which for this model are adaptive thinking at effort `high`. With adaptive thinking the model decides for itself whether to reason privately before it answers. `max_tokens` is 16,000 so that thinking cannot cut a reply short. **What the defaults did in the pilot:** no private reasoning at all (0 thinking tokens in 40 calls). The model reasoned in the open instead: every direct reply (3 point, 19 quantile) carried a few sentences of working before its JSON, although the system prompt asks for JSON only, and so did 6 of the 18 decomposition replies. **In the main run:** hidden thinking in 8% to 20% of calls depending on the kind of call (10% of all output tokens), and working in plain text before the JSON in 91% of the direct-quantile replies, 83% of the point replies and 54% of the decomposition replies (`scripts/reply_stats.py`).
- No fallback to another model. A refusal is a failed forecast.
- The served model id, stop reason and token counts are stored with every reply. A change of served model id during the run is reported.
- Route: a request is sent either directly or through the Message Batches API (`eval/batch.py`). Both routes use the same model and the same request body, built by one function. A batch is answered within a day instead of at once and is billed at half price. Every stored reply records its route. With batches, the one fresh attempt after an invalid reply goes out in a second round, after the first replies are in.

## Pilot

Before the main run, `eval/pilot.py` sends the full set of 13 calls for three questions that are not in the dataset. It checks the API plumbing and measures tokens per item for the cost estimate. Nothing in it is scored against an answer and no evaluation item is touched. If the pilot shows a failure caused by the harness (a reply the parser should have read), the fix is made before the main run and listed under Deviations with its reason.

**Pilot result (2026-11-29).** 40 calls: the 39 planned and one repeat. Every method produced a valid forecast for all three questions. All replies came from `claude-sonnet-5-5` and ended normally. 17,648 input and 16,888 output tokens, US$0.20. The replies are in `results/pilot_cache.jsonl`, the output as it was printed in `results/pilot_report.txt`. The one repeat was caused by the harness, not by the model; see Deviation D1. With D1 applied, the same stored replies give the same forecasts from 39 calls (`results/pilot_report_after_parser_fix.txt`).

## Methods (all prompts in `vmc/prompts.py`, version 2026-11-28.2, unchanged)

| id | description |
|---|---|
| point | direct point estimate, one draw |
| dq | direct 5-quantile elicitation, one draw, metalog fit (log space) |
| dq_pw | same reply as dq, piecewise normal-score tails |
| dq_ens | 5 further direct elicitations, linear pool |
| vmc | decomposition, one draw, Gaussian copula with elicited Spearman correlations, scrambled Sobol, 16,384 draws |
| vmc_ind | same reply as vmc, inputs forced independent |
| vmc_self | same reply as vmc, the model's own quantiles for the answer, with no simulation |
| vmc_pw | same reply as vmc, piecewise tails |
| vmc_ens | 5 further decompositions, linear pool |

The direct and decomposition prompts share the calibration instruction word for word. That is 13 calls per item: 1 point, 1 + 5 direct, 1 + 5 decomposition.

The single-versus-ensemble contrasts (H4, H5) compare 1 draw against a pool of 5 draws from the same sampling distribution.

## What counts as a valid forecast

A reply is invalid if it has no JSON object; if a set of quantiles is not exactly the 5/25/50/75/95 levels with finite numbers; if a value is at or below its stated lower bound (0 when omitted); if the formula does not parse, uses an undeclared name or calls a function with the wrong number of arguments; or if more than half of the simulated draws are not finite and positive. A point estimate must be finite and positive.

If a reply holds more than one JSON object, the last one is the answer (Deviation D1).

Two repairs are allowed and counted: quantile values listed out of order are sorted, and tied values are nudged apart by a factor of 1e-6.

After an invalid reply the same request is sent once more. This holds for every method. What is still invalid is a failed forecast for that item and method. An ensemble is pooled if at least 2 of its 5 members are valid.

## Scoring

Everything is scored on log10 of the answer. The primary metric is mean CRPS, computed from 99 quantiles (this reads 0.4% to 1.0% higher than exact CRPS for every method). Secondary metrics are 50% and 90% coverage, the 90% interval score, Cooke's calibration score (5/50/95), PIT histograms, median |log10 error| and fp_score.

Recalibration is fitted on the calibration split only. Each method's fit uses the calibration items on which that method produced a valid forecast.
- an affine transform of each method's log10 quantiles, fitted to minimize CRPS; this is used for CRPS. A fit on the edge of its search range (scale 0.5 to 20, shift ±1.5) is flagged in the report.
- conformalized quantile regression; this is used for coverage

## Which items are scored

**Primary: every test item.** If a method has no valid forecast for an item, it is scored there with the fallback forecast: the empirical distribution of the calibration answers (log10). The fallback uses no model output, is the same for every method, and is not recalibrated. This way a method cannot improve its score by failing on the items where it would do badly.

Sensitivity: the complete-case analysis as first registered (an item is dropped if any method fails on it), and the items where both methods of a contrast answered.

## Hypotheses and tests

The test is a paired bootstrap over test items, with 10,000 resamples and a two-sided 95% CI. The recalibration fit is held fixed, so intervals are conditional on it.

- **H1 (primary, unadjusted):** recalibrated CRPS(vmc) < recalibrated CRPS(dq).
- H2: raw CRPS(vmc) < raw CRPS(dq).
- H3: raw CRPS(vmc) < raw CRPS(vmc_ind), on the same elicitation.
- H4: recalibrated CRPS(vmc_ens) < recalibrated CRPS(vmc).
- H5: recalibrated CRPS(vmc_ens) < recalibrated CRPS(dq_ens).
- H6: recalibrated CRPS(vmc) < recalibrated CRPS(vmc_self). Both come from the same reply, so this isolates the simulation step from the decomposition reasoning. If H1 holds and H6 does not, the gain comes from making the model decompose, not from Monte Carlo.
- S1: raw 90% coverage of vmc vs dq.
- S2: metalog vs piecewise tails.

H2 through H6, S1 and S2 are Holm-adjusted as a family. The analysis by number of program facts is exploratory.

**Decision rule:** VMC "works" only if the H1 CI over all test items lies entirely below 0. If it lies entirely above 0, VMC is worse. Otherwise no difference was detected. The report prints this verdict from the interval by a rule written before the data existed.

H1 is also computed four other ways: complete case; items where both methods answered; piecewise tails on both sides (vmc_pw vs dq_pw); and without the `suspect` items (recalibration refitted without them). If any of these gives a different verdict from the primary one, the result is reported as **not robust**, whatever the primary verdict is. A sign test and the median paired difference are reported as descriptions.

If H2 is significant and H1 is not, the conclusion is that VMC's raw calibration advantage is fully replicated by recalibrating direct elicitation.

What H1 can and cannot say: the model reasons before the direct answers too. In the pilot it did so in plain text ahead of the JSON, often with a small decomposition of its own. H1 therefore compares "decompose into stated distributions and simulate" with "reason freely, then state quantiles directly". It does not compare VMC with an answer given without reasoning.

## Power (from `scripts/synthetic_study.py`, 400 replicates each, 110 calibration and 326 test items)

Simulated forecasters with direct error sd 0.6 (log10) and spread understated by half. Share of replicates in which the H1 interval lies entirely below 0:

| setting | no true difference: interval excludes 0 | 10% gain detected | 20% gain detected | 30% gain detected |
|---|---|---|---|---|
| clean answer key, errors of the two methods unrelated | 5% | 43% | 96% | 100% |
| clean answer key, errors correlated 0.7 | 6% | 72% | 100% | 100% |

With no true difference, the interval excluded 0 in 5% (errors unrelated) and 6% (errors correlated) of replicates (nominal 5%).

A 20% accuracy gain will almost always be detected. A 10% gain will be detected in 43% to 72% of runs, depending on how strongly the two methods' errors go together. The first row assumes the two methods' errors on the same item are unrelated, which is pessimistic; the second assumes a correlation of 0.7.

## Deviations

Changes made after the pilot. D1 to D3 were made on 2026-11-29 before any forecast for an evaluation item existed; D1 and D2 come from pilot questions that are not in the dataset. D4 was made after the run and touches stored text only. No rule of the analysis was changed after the forecasts existed.

| # | change | reason |
|---|---|---|
| D1 | The parser takes the last JSON object in a reply. Before, it took everything from the first `{` to the last `}` and rejected the reply if that was not one JSON document. | One pilot reply (direct quantiles) gave its answer, noticed that its 25th percentile was above its median, wrote "Correction" and gave the answer again. The parser saw two objects, rejected the reply and spent a second call. The reply had a JSON object, so by the rule above it was valid, and the answer the model ended on was plain to read. Left alone, this would turn self-corrected answers into failed forecasts for a reason unrelated to forecast quality, in whichever method corrects itself more often. Every reply the old parser read is read exactly as before (checked on all 40 pilot replies, `tests/test_pilot_findings.py`). |
| D2 | Wording only: the plan said the model "reasons privately before every answer". The settings did not change; the description did. | The pilot showed no private reasoning and open reasoning instead (see "Model and request settings"). How H1 is to be read was reworded to match. |
| D3 | The run script got a spending limit (`--max-cost-usd`), and the main run was started with a limit of US$45. | Protection against a cost overrun. The limit stops a run and changes no forecast. It was not reached (the run cost about US$36). |
| D4 | Before publication, passages in the stored replies that repeat six or more consecutive words of a dataset question were replaced by `[...]` (250 of 5,829 replies; `scripts/redact_cache.py`). | The dataset's text is not ours to redistribute, and a model often restates its question. Only free text was edited. The forecasts rebuilt from the redacted replies are identical to those of the raw run (`scripts/compare_forecasts.py`), and the analysis uses them. |

## Run record

- Pilot: 2026-11-29, 40 calls, US$0.20.
- Main run: 2026-11-29, 13:40 to 14:34 UTC, standard route (not batches), code at commit `ef65022`, 8 requests at a time. 5,668 first requests and 161 second attempts, 5,829 replies, all from `claude-sonnet-5-5`, all ended normally. 2,681,703 input tokens and 3,057,102 output tokens, about US$36 at list price.
- Valid forecasts out of 436: point 436, direct quantiles 435, direct ensemble 435, VMC 423, VMC ensemble 431. Every invalid one has the same cause: a quantile at or below its lower bound.
- The analysis was run once, on the same day, and is reported as it came out (`results/report_sonnet.md`). An independent recomputation of H1 that shares no code with the analysis script gives the same verdict (`scripts/recheck_h1.py`).
- Result: H1 = +0.086, 95% CI [-0.005, +0.188]. No difference detected; all five readings agree.

## Amendments of 2026-11-29 (before any forecast)

| # | change | reason |
|---|---|---|
| A1 | Stage-2 audit of the stated answers; 304 of 740 distinct questions removed, 91 marked `suspect`. | A hand check found about 35% of the audited answers wrong by orders of magnitude. With that share of bad answers the test had little chance of detecting a 20% accuracy gain, and coverage figures would have measured the answer key, not the model. |
| A2 | Primary analysis over all test items with a fallback forecast for failures. Complete case kept as a sensitivity analysis. | Under the complete-case rule a method gains by failing on hard items. In a simulated case the sign of H1 flipped. |
| A3 | Repeated questions kept once, test copy preferred. | 76 questions were in both the calibration and the test pool. |
| A4 | All 110 + 326 eligible items are used. The first version sampled 150 + 300 from a larger pool with seed 20261128. | After A1 and A3 fewer than 150 calibration items remain. Using every item also removes the dependence on a random-number generator. Calls: 5,668 instead of about 5,850. |
| A5 | One fresh attempt after any invalid reply. The first version retried only replies without JSON. | The decomposition has many more ways to be invalid, so it failed more often for reasons unrelated to forecast quality. |
| A6 | Stricter validity: exactly the five quantiles; a value at or below its bound is invalid instead of being raised to 1e-9; finite positive point estimates; function arity checked. | Each of the old behaviours accepted a reply and silently turned it into a forecast the model did not give. |
| A7 | Request settings written down: `max_tokens` 16,000 (the code had 2,000), thinking and effort at API defaults, no fallback model. The cache key includes them. | The model thinks by default and thinking counts toward `max_tokens`; long replies would have been cut off. |
| A8 | Ensemble pool computed by inverting the average CDF. | The sampled version clamped members at their 1st and 99th percentiles and added noise. |
| A9 | Stage-1 audit loads the dataset's unit aliases and accepts dollar answers built from bare numbers; units glued to the number are kept. | 18 correct items had been rejected; some prompts asked for "a plain number" where the answer has a unit. The prompt templates did not change. |
| A10 | H1 reported under five readings with a robustness flag; verdict printed by a fixed rule; sign test and median added as descriptions. | The first version never recomputed H1 with piecewise tails, although the README said the tail choice was checked. |
| A11 | Power section replaced. | The earlier figures came from 40 replicates of a different sample size and did not reproduce from the committed code. There was no false-positive estimate. |
| A12 | Contamination probe split by how round the stated answer is. | Round answers match by chance. |
| A13 | The main run may be sent through the Message Batches API. | Half the price for the same requests, and the answers are kept on the provider's side for 29 days, so a lost machine does not lose paid work. Requests are independent, so the order in which they are answered does not matter. Added before any forecast and before the pilot. |

Unchanged: the question, the nine methods, the prompts, the model, the metric, the eight contrasts, the Holm family, the bootstrap, and the decision rule's threshold.
