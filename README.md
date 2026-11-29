# Verbalized Monte Carlo (VMC)

VMC asks an LLM to break a numeric question into input quantities and give 5 quantiles for each input, plus rank correlations between them. It then combines the inputs by quasi-Monte Carlo simulation into a full predictive distribution. Verbalized Sampling asks a model for one distribution over answers. VMC asks for distributions over the parts and lets the simulation do the arithmetic.

This repo treats VMC as a hypothesis to test rather than a product to ship. The question is whether decomposition plus simulation gives better-calibrated uncertainty than asking the model for an interval directly, once both are recalibrated. Prior work shows LLM intervals on Fermi problems are badly overconfident and that conformal recalibration repairs much of that (Epstein et al., 2025). Recalibrated direct elicitation is therefore the bar to beat.

## Result

**VMC did not beat asking the model directly.** On 326 Fermi questions, with `claude-sonnet-5-5` and both methods recalibrated, the preregistered contrast H1 (mean CRPS of VMC minus mean CRPS of direct elicitation; negative would favor VMC) is **+0.086, 95% CI [-0.005, +0.188]**. By the rule fixed before any forecast existed, that is "no difference detected". The estimate itself points against VMC, and the interval rules out a VMC advantage of more than about 1%.

| on the 326 test questions | direct quantiles | VMC |
|---|---|---|
| mean CRPS after recalibration (lower is better) | 0.471 | 0.557 |
| mean CRPS before recalibration | 0.489 | 0.601 |
| 90% intervals that contained the answer, before recalibration | 61% | 49% |
| same, after recalibration | 96% | 94% |
| median width of the 90% interval, before recalibration (orders of magnitude) | 1.05 | 0.70 |
| questions without a usable forecast | 1 | 8 |
| questions on which the method scored better | 190 | 136 |

What the run shows:

1. **Decomposing made the model more overconfident, not less.** VMC's raw 90% intervals were a third narrower and contained the answer 49% of the time against 61% (S1: -0.12 [-0.17, -0.07], Holm-adjusted p = 0.0007). The simulation is not what narrows them. The model's own quantiles for the answer, given in the same reply after it had decomposed, were just as narrow, and simulation against that own combination shows no difference (H6: -0.010 [-0.030, +0.005]).
2. **Recalibration is what repairs coverage, for both methods.** A two-parameter correction fitted on 110 separate questions brings 90% coverage to 96% and 94%. This agrees with Epstein et al. (2025). Once both are corrected, VMC has no edge left.
3. **VMC fails more often, and that is most of its deficit.** 13 of 436 decompositions were unusable, all for one reason: the model gave a quantile of zero (or below the stated lower bound) for an input, which a method working in log space cannot use. Every test question is scored, and a failed forecast gets a wide fallback, so the 9 test questions on which either method failed account for 64% of the H1 gap. On the 317 questions both methods answered the difference is +0.031 [-0.041, +0.091]. That is still no advantage.
4. **Stated correlations did nothing measurable** (H3: +0.0001 [-0.0006, +0.0008]). Only 26% of the decompositions stated any.
5. **Pooling five runs helps VMC a little**, mostly by failing less often (H4: -0.052 [-0.137, +0.002]), and still does not beat pooled direct elicitation (H5: +0.030 [-0.046, +0.098]).
6. All five preregistered readings of H1 give the same verdict (all items, items both methods answered, complete case, piecewise tails, without the doubtful answers). Nothing in the exploratory split by number of facts suggests that VMC helps on deeper problems, but only 27 test questions have four or more facts.

Limits that matter for reading this:

- **One model, one dataset, mostly shallow questions.** 231 of the 326 test questions need only two facts, which leaves little for a simulation to combine.
- **The direct baseline is not a gut answer.** In 91% of the direct-quantile replies the model wrote out some working before its JSON, often a small decomposition of its own, although it is asked for JSON only. Hidden thinking was used in 8% to 20% of calls, depending on the kind of call (10% of all output tokens). H1 compares "decompose into stated distributions and simulate" with "reason freely, then state quantiles".
- **The model may have seen some of these questions.** 6.4% of its point estimates are within 1.2% of the dataset's answer (7.1% where the answer has three or more significant digits). Recall would help the direct method more than VMC.
- **The answer key was cleaned by a language model** before any forecast existed (`docs/LABEL_AUDIT.md`).
- **This is one implementation of the idea.** A version that could take a zero quantile would not have had the 13 failures. The comparison on questions both methods answered suggests that this would not change the verdict.

The full report is `results/report_sonnet.md`. The run made 5,829 calls (2.68 million input and 3.06 million output tokens, about US$36 at list price) on 2026-11-29; the pilot before it made 40 calls for US$0.20.

## Status

| part | state |
|---|---|
| Core library (distributions, safe formulas, copula, Sobol QMC, sensitivity, scoring, recalibration, cached backends) | built; 169 tests pass |
| Independent review of code, maths and design | done 2026-11-29; 29 findings, all addressed before any forecast (`docs/REVIEW.md`) |
| Audit of the dataset's answer key | done in two stages; 436 of 867 items kept (`docs/LABEL_AUDIT.md`) |
| Preregistered eval harness (9 methods, 8 contrasts) | built; plan amended before data collection (`eval/PREREGISTRATION.md`) |
| Synthetic known-answer study and power analysis | run; results in `results/synthetic/` |
| Pilot on three questions that are not in the dataset | run 2026-11-29: 40 calls, US$0.20, every method produced a forecast (`results/pilot_report.txt`) |
| Live LLM evaluation | run 2026-11-29: 436 questions, 5,829 calls, analysed once as preregistered (`results/report_sonnet.md`) |

The synthetic study below shows that the measuring instrument works: it recovers effects that were deliberately planted, and it does not reward a method for failing. That is what makes the null result above informative.

## Quickstart

```bash
pip install -e ".[anthropic,eval,dev]"
pytest -q

# simulate a hand-written model, no LLM
vmc run-model examples/piano_tuners.json

# one question with an LLM (needs an API key, see below); every call is cached
vmc ask "How many litres of coffee are drunk in Montreal per day?" --unit L --compare-direct
```

The Anthropic key is read from the environment variable `VMC_API_KEY`. If that is not set, the SDK's usual lookup applies (`ANTHROPIC_API_KEY`). The key is never written to the cache, the logs or any result file.

Use `pip install -e`. A plain `pip install .` copies the package, and the tests then run against the copy instead of the files you edit.

`run-model` prints the fitted input distributions, output quantiles, the Monte Carlo standard error and a rank-based sensitivity table showing which input drives the spread.

## Reproducing the evaluation

```bash
git clone https://github.com/allenai/fermi.git ../fermi               # commit dfd4cee
python scripts/audit_fermi.py ../fermi data/fermi_audit.json          # stage-1 audit; reproduces the committed file
python scripts/freeze_items.py                                        # frozen item list from both audit stages
python scripts/synthetic_study.py --fermi-dir ../fermi                # known-answer check and power, about 40 min
python eval/pilot.py --backend anthropic:claude-sonnet-5-5 --cache results/pilot_cache.jsonl   # 39 calls on 3 non-dataset questions
python eval/run_eval.py --fermi-dir ../fermi --backend anthropic:claude-sonnet-5-5 \
    --cache results/cache_sonnet.jsonl --out results/forecasts_sonnet.jsonl
python eval/analyze.py results/forecasts_sonnet.jsonl --fermi-dir ../fermi --report results/report_sonnet.md
```

The run uses 110 calibration items and 326 test items at 13 calls per item: 5,668 calls, plus one more for each reply that comes back invalid (161 in the published run). Re-running with the same cache file makes zero calls and reproduces every number (`--backend replay` reads the model name and settings from the cache). `--max-cost-usd` stops a run once its calls have cost a set amount; the published run had a limit of US$45 and did not reach it.

**Checking the published numbers without an API key.** The replies of the published run are in `results/cache_sonnet.jsonl`, so nothing has to be paid for again:

```bash
python eval/run_eval.py --fermi-dir ../fermi --backend replay --cache results/cache_sonnet.jsonl --out /tmp/forecasts.jsonl
python scripts/compare_forecasts.py results/forecasts_sonnet.jsonl /tmp/forecasts.jsonl    # must say "identical": true
python eval/analyze.py results/forecasts_sonnet.jsonl --fermi-dir ../fermi --report /tmp/report.md
python scripts/recheck_h1.py --fermi-dir ../fermi      # H1 recomputed by a second implementation that shares no code with analyze.py
python scripts/reply_stats.py results/cache_sonnet.jsonl   # hidden thinking and visible working, by kind of call
```

**Half price through batches.** The same requests can go through the Message Batches API, which answers within a day instead of at once and bills every token at half price:

```bash
python eval/batch.py plan   --fermi-dir ../fermi --cache results/cache_sonnet.jsonl        # counts the requests, sends nothing
python eval/batch.py submit --fermi-dir ../fermi --cache results/cache_sonnet.jsonl --yes
python eval/batch.py fetch  --cache results/cache_sonnet.jsonl --wait                      # stores the answers in the cache
# repeat submit and fetch until plan says nothing is left (round 2 holds the second attempts), then:
python eval/run_eval.py --fermi-dir ../fermi --backend replay --cache results/cache_sonnet.jsonl --out results/forecasts_sonnet.jsonl
```

The request bodies come from the same function as direct calls and the answers land in the same cache, so the forecasts do not depend on the route; a test checks that the two routes give identical forecast rows. The batch tool refuses to submit while an earlier batch has not been fetched, so the same requests cannot be paid for twice by accident. The cache holds replies and prompt hashes, not prompts, and the forecast file holds item ids, not questions or answers, so both can be published. One more step is needed first, because a model often restates the question before it answers: `scripts/redact_cache.py` replaces any passage that repeats six or more consecutive words of a dataset question with `[...]`. It edits only the free text around an answer and the description strings inside it, never a name, a number or a formula, and it refuses to write its output unless every reply still parses to the same answer. `scripts/compare_forecasts.py` then confirms that the forecasts rebuilt from the redacted cache equal the ones from the raw run. In the published run 250 of the 5,829 replies had such a passage replaced, and the forecasts are identical before and after. The raw replies are not published. The dataset itself ships without a license file and is not copied here; question text and answers are read from your own clone. (One six-word phrase of a dataset question, "what is the total mass of", also occurs in a pilot question that was written for this repository.)

For a contamination-resistant check, write questions whose answers you can verify but which postdate the model's training cutoff. Put them in a JSON list of `{question, answer, unit}`, pass it with `--holdout`, and analyze it with `--split holdout`.

## The answer key had to be cleaned first

The public repo contains 867 realFP items (185 train, 125 val, 557 test), not the 928 its README states.

**Stage 1** recomputes every annotated program with units. 837 items have a stated answer within 10x of their own program and at least two facts. 6 are about 100x off (percent written as a fraction or the reverse), 1 has a unit error, 1 has a non-positive answer, 22 are single-fact lookups.

**Repeats.** Those 837 items are only 740 distinct questions, and 76 questions sit in both the official train/val files and the official test file. Each question is kept once.

**Stage 2.** Agreeing with your own program is not the same as being right. The first test item divides the volume of the oceans by a golf ball volume given as 4e-5 km³; the real value is about 4e-14 km³, so the stated answer is wrong by nine orders of magnitude and passes stage 1 anyway. A hand check of 20 random items found 7 unusable, so all 740 questions were read. 185 have a stated answer wrong by 10x or more for a reason that can be named, and 119 cannot be answered at all. They were removed before any forecast existed. 91 doubtful ones are kept and marked, and the analysis is repeated without them.

That leaves **436 questions: 110 for calibration, 326 for the test**. `docs/LABEL_AUDIT.md` has the protocol, the limits (one reviewer, a language model, working from memory; a second rater agreed with it on 88% of a 60-question sample) and what a dirty answer key does to the experiment: with 30% bad answers the chance of detecting a real 20% accuracy gain drops from near 100% to between 19% and 42%.

## What the synthetic study shows

A simulated forecaster sees the true answer and reports beliefs with chosen error and miscalibration (`scripts/synthetic_study.py`). It runs through the full harness on the 436 frozen items. Scores are log10 CRPS; a negative difference favors the first method.

| planted scenario | what should happen | H1 over all items | H1 on items both answered | H2: raw | H3: copula vs independence | raw 90% coverage (direct / VMC) |
|---|---|---|---|---|---|---|
| A: no real difference | H1 null | -0.003 [-0.038, +0.032] | -0.003 [-0.038, +0.032] | +0.007 [-0.040, +0.054] | 0 (none claimed) | 0.63 / 0.50 |
| B: VMC 30% more accurate | H1 detects it | -0.104 [-0.134, -0.074] | -0.104 [-0.134, -0.074] | -0.100 [-0.141, -0.060] | 0 (none claimed) | 0.63 / 0.50 |
| C: VMC only less overconfident | raw coverage differs, H1 null | -0.003 [-0.037, +0.033] | -0.003 [-0.037, +0.033] | -0.039 [-0.086, +0.007] | 0 (none claimed) | 0.45 / 0.77 |
| D: input correlations stated correctly | H3 detects it | -0.003 [-0.038, +0.032] | -0.003 [-0.038, +0.032] | -0.007 [-0.053, +0.040] | -0.014 [-0.016, -0.012] | 0.63 / 0.62 |
| E-oracle: VMC better on easy items, much worse on hard ones, never fails | H1 says worse | +0.103 [+0.046, +0.164] | +0.103 [+0.046, +0.164] | +0.133 [+0.057, +0.214] | 0 (none claimed) | 0.63 / 0.50 |
| E: same forecaster, but it fails on 75% of the hard items | H1 must not say better | +0.703 [+0.506, +0.928] | -0.013 [-0.062, +0.039] | +0.703 [+0.503, +0.931] | 0 (none claimed) | 0.63 / 0.63 |

Scenarios A, C and D share the same random draws (only the stated spreads differ), so their H1 values are one draw seen three times. They show that recalibration removes a pure spread difference; they are not three independent checks. The error rates come from replicated runs:

| setting (400 replicates each, 110 calibration and 326 test items) | no true difference: interval excludes 0 | 10% gain detected | 20% gain detected | 30% gain detected |
|---|---|---|---|---|
| clean answer key, errors of the two methods unrelated | 5% | 43% | 96% | 100% |
| clean answer key, errors correlated 0.7 | 6% | 72% | 100% | 100% |
| 30% bad answers, errors unrelated | 6% | 7% | 19% | 33% |
| 30% bad answers, errors correlated 0.7 | 7% | 18% | 42% | 66% |

Four points:

1. **Scenario C is why the bar is set after recalibration.** A method can look better raw purely because it is less overconfident (90% coverage 0.77 against 0.45). Once a two-parameter correction is applied to both, the advantage is gone.
2. **Scenario A shows a hidden cost of decomposition.** If the forecaster's input errors share a bias that it does not report as a correlation, sampling the inputs as independent makes VMC more overconfident than direct elicitation (0.50 against 0.63 coverage). Eliciting correlations is not decoration.
3. **Scenario E is why failures are scored, not dropped.** VMC is built to be worse there and to fail on most of the items where it is worst. Scored on the items it answered, it looks no different from direct. Scored on all items, with a fallback forecast where it failed, it is clearly worse, and the report flags the disagreement.
4. **Power.** With 326 test items a 20% accuracy gain is detected 96% to 100% of the time and a 10% gain 43% to 72%. A smaller gain can go undetected.

Limits of this study: the simulated forecaster is lognormal with one constant overconfidence factor, so the two-parameter recalibration is exactly the right fix for it. A real model's miscalibration varies by item. Ensembles come out slightly worse than single runs here (H4 = +0.006 [+0.001, +0.010] in scenario A) because the simulator's extra samples add noise without adding information; a real model may behave differently.

## How the result is read

These rules were written before the run.

- The verdict comes from one interval: H1, the mean CRPS difference between VMC and direct elicitation after recalibrating both, over all 326 test items. Entirely below 0: VMC works. Entirely above: it is worse. Otherwise: no difference detected.
- The report repeats H1 four other ways (complete case, items both methods answered, piecewise tails on both sides, without the doubtful answers). If any disagrees, the result is "not robust".
- **A failed forecast is expensive.** The fallback costs about 2.7 CRPS units per item, against about 0.35 for an ordinary forecast, so a method that fails a few percent more often can lose on that alone. The reading "items where both methods answered" shows the comparison with failures set aside. If the two disagree, quote both.
- H6 separates the two things VMC does. If VMC wins on H1 but not on H6, the gain comes from making the model decompose, not from the simulation.
- **The direct baseline is not a gut answer.** In the pilot `claude-sonnet-5-5` used no private reasoning (0 thinking tokens), but it wrote a few sentences of working before every direct answer, often a small decomposition of its own, although it is asked for JSON only. In the main run it did the same in 91% of the direct-quantile replies and also used some hidden thinking (8% to 20% of calls). H1 therefore compares "decompose into stated distributions and simulate" with "reason freely, then state quantiles directly".
- **Most questions are shallow.** 231 of the 326 test items have only two annotated facts, so there is little for a simulation to combine.
- **Contamination cuts one way.** The dataset has been public since 2021. A recalled answer helps direct elicitation more than VMC, so a null or negative result has that as an alternative explanation. The report includes a probe for it.
- **One model, one dataset.** Whatever comes out holds for this model on these questions.

## Design choices, briefly

- **Quantiles, not discrete probabilities.** Five quantiles per input is the standard format in structured expert judgment (Cooke, 1991; O'Hagan et al., 2006), and it can be scored directly.
- **Metalog fit in log space** (Keelin, 2016). It passes exactly through the elicited points and respects the zero bound. Tails beyond 5/95 are an assumption, not data: metalog tails are heavier than normal. H1 is recomputed with normal-score piecewise tails on both sides to check that the verdict does not hinge on this choice.
- **Gaussian copula on Spearman correlations**, using Pearson = 2 sin(pi rho / 6). Impossible correlation sets are repaired by eigenvalue clipping, and the report says how often.
- **Scrambled Sobol sequences** with randomized replicates, so every output carries a Monte Carlo standard error.
- **The formula an LLM writes is parsed into a restricted AST:** arithmetic, declared names and seven functions with checked argument counts. It is never passed to `eval`.
- **Scoring on log10:** CRPS, pinball loss, coverage, interval score, PIT, Cooke calibration, and the paper's fp_score. CRPS is computed from 99 quantiles and reads about 1% high for every method.
- **Recalibration fitted on the calibration split only:** affine for CRPS, conformalized quantile regression for coverage (Romano et al., 2019).
- **Every test item is scored.** A method with no valid forecast for an item gets a fallback there: the spread of the calibration answers. Failure rates, second attempts, repairs and dropped simulation draws are in the report.
- **One draw per call.** The API no longer accepts a temperature. Single runs are one sample at default sampling and ensembles pool five more.

## Layout

```
vmc/            library: quantiles, formula, sampling, model, engine, scoring, recalibrate, backends, prompts, elicit, cli
eval/           run_eval.py, analyze.py, pilot.py, batch.py (half-price route), PREREGISTRATION.md
scripts/        audit_fermi.py (stage 1), freeze_items.py, synthetic_study.py, redact_cache.py, compare_forecasts.py,
                recheck_h1.py, reply_stats.py
tests/          analytic, hand-computed and synthetic-truth tests
data/           fermi_audit.json, label_audit_stage2.json, frozen_items.json (ids, flags and reasons; no question text)
results/        report_sonnet.md (the result), forecasts and replies of the main run, the pilot, the synthetic study
docs/           REVIEW.md (independent review), LABEL_AUDIT.md, TASK_PROMPT.md
REVIEW_PROMPT.md  the prompt the review answered
LICENSE         MIT
```

## License

MIT, see `LICENSE`. It covers what is in this repository. The Fermi dataset is not part of it: get the questions and answers from [allenai/fermi](https://github.com/allenai/fermi), which ships without a license file.

## References

Cooke, R. M. (1991). *Experts in uncertainty: Opinion and subjective probability in science*. Oxford University Press.

Epstein, E. L., Winnicki, J., Sornwanee, T., & Dwaraknath, R. (2025). *LLMs are overconfident: Evaluating confidence interval calibration with FermiEval* (arXiv:2510.26995). arXiv. https://arxiv.org/abs/2510.26995

Hanea, A. M., & Nane, G. F. (2021). An in-depth perspective on the classical model. In A. M. Hanea, G. F. Nane, T. Bedford, & S. French (Eds.), *Expert judgement in risk and decision analysis*. Springer.

Kalyan, A., Kumar, A., Chandrasekaran, A., Sabharwal, A., & Clark, P. (2021). How much coffee was consumed during EMNLP 2019? Fermi problems: A new reasoning challenge for AI. In *Proceedings of the 2021 Conference on Empirical Methods in Natural Language Processing*. Association for Computational Linguistics.

Keelin, T. W. (2016). The metalog distributions. *Decision Analysis, 13*(4), 243-277. https://doi.org/10.1287/deca.2016.0338

O'Hagan, A., Buck, C. E., Daneshkhah, A., Eiser, J. R., Garthwaite, P. H., Jenkinson, D. J., Oakley, J. E., & Rakow, T. (2006). *Uncertain judgements: Eliciting experts' probabilities*. Wiley.

Romano, Y., Patterson, E., & Candes, E. J. (2019). Conformalized quantile regression. In *Advances in Neural Information Processing Systems 32*.

Zhang, J., Yu, S., Chong, D., Sicilia, A., Tomz, M. R., Manning, C. D., & Shi, W. (2025). *Verbalized sampling: How to mitigate mode collapse and unlock LLM diversity* (arXiv:2510.01171). arXiv. https://arxiv.org/abs/2510.01171
