# Verbalized Monte Carlo (VMC)

VMC asks an LLM to break a numeric question into input quantities and give 5 quantiles for each input, plus rank correlations between them. It then combines the inputs by quasi-Monte Carlo simulation into a full predictive distribution. Verbalized Sampling asks a model for one distribution over answers. VMC asks for distributions over the parts and lets the simulation do the arithmetic.

This repo treats VMC as a hypothesis to test rather than a product to ship. The question is whether decomposition plus simulation gives better-calibrated uncertainty than asking the model for an interval directly, once both are recalibrated. Prior work shows LLM intervals on Fermi problems are badly overconfident and that conformal recalibration repairs much of that (Epstein et al., 2025). Recalibrated direct elicitation is therefore the bar to beat.

## Status

| part | state |
|---|---|
| Core library (distributions, safe formulas, copula, Sobol QMC, sensitivity, scoring, recalibration, cached backends) | built; 37 tests pass |
| Label audit of the raw Fermi dataset | run; results in `data/fermi_audit.json` |
| Preregistered eval harness (9 methods, 8 contrasts) | built; validated end to end on simulated forecasters |
| Synthetic known-answer study and power analysis | run; results in `results/synthetic/` |
| **Live LLM evaluation** | **not run.** The build environment had no API key. It takes one command (below). |

Nothing here yet says whether VMC works on a real LLM. What is shown so far is that the measuring instrument works: it recovers effects that were deliberately planted.

## Quickstart

```bash
pip install ".[anthropic,eval,dev]"
pytest -q

# simulate a hand-written model, no LLM
vmc run-model examples/piano_tuners.json

# one question with an LLM (needs ANTHROPIC_API_KEY); every call is cached
vmc ask "How many litres of coffee are drunk in Montreal per day?" --unit L --compare-direct
```

`run-model` prints the fitted input distributions, output quantiles, the Monte Carlo standard error and a rank-based sensitivity table showing which input drives the spread.

## Reproducing the evaluation

```bash
git clone --depth 1 https://github.com/allenai/fermi.git ../fermi
python scripts/audit_fermi.py ../fermi data/fermi_audit.json        # rebuilds the audit
python scripts/synthetic_study.py --fermi-dir ../fermi               # known-answer check, about 12 min
python eval/run_eval.py --fermi-dir ../fermi --backend anthropic:claude-sonnet-5-5 \
    --cache results/cache_sonnet.jsonl --out results/forecasts_sonnet.jsonl
python eval/analyze.py results/forecasts_sonnet.jsonl --report results/report_sonnet.md
```

Commit `eval/PREREGISTRATION.md` before the live run. The default run uses 150 calibration items and 300 test items, at about 13 calls per item, so roughly 5,900 calls. Re-running with the same cache file makes zero calls and reproduces every number. Ship the cache with the results.

For a contamination-resistant check, write questions whose answers you can verify but which postdate the model's training cutoff. Put them in a JSON list of `{question, answer, unit}`, pass it with `--holdout`, and analyze it with `--split holdout`.

## Audit of the raw dataset

The public repo contains 867 realFP items (185 train, 125 val, 557 test), not the 928 the paper reports. Each item's annotated program was recomputed with units:

- 841 consistent: the stated answer is within a factor of 10 of its own program
- 6 inconsistent: all about 100x off, which looks like percent-versus-fraction slips
- 19 that fail on unit mismatches
- 1 non-positive answer
- 22 single-fact lookups with nothing to decompose, excluded from the eval

The eval draws from the 819 consistent, decomposable items.

The audit cannot catch wrong facts. The very first test item puts a golf ball's volume at 4e-5 km³, about 10 orders of magnitude too large, yet it is internally consistent. Label noise like this hits every method alike but costs statistical power, so median CRPS is reported alongside the mean. Only item ids and flags are stored here; question text is re-read from the raw dataset, which ships without a license file.

## What the synthetic study shows

A simulated forecaster sees the true answer and reports beliefs with chosen error and miscalibration (`scripts/synthetic_study.py`). It runs through the full harness on the real 450 frozen items. Scores are log10 CRPS; a negative difference favors the first method.

| planted scenario | what should happen | H1: VMC vs direct, recalibrated | H2: same, raw | H3: copula vs independence | raw 90% coverage (direct / VMC) |
|---|---|---|---|---|---|
| A: no real difference | H1 null | -0.018 [-0.055, +0.020] | -0.008 [-0.057, +0.041] | 0 (no correlation claimed) | 0.61 / 0.52 |
| B: VMC 30% more accurate | H1 detects it | -0.115 [-0.149, -0.082] | -0.117 [-0.160, -0.075] | 0 | 0.61 / 0.52 |
| C: VMC only less overconfident | H2 yes, H1 no | -0.018 [-0.055, +0.020] | -0.058 [-0.106, -0.009] | 0 | 0.42 / 0.74 |
| D: input correlations stated correctly | H3 detects it | -0.018 [-0.055, +0.020] | -0.023 [-0.070, +0.025] | -0.015 [-0.017, -0.012] | 0.61 / 0.64 |

H6 compares the simulation with the model's own combination from the same reply. The simulator gives both the same median, so H6 should be about 0 after recalibration, and it is in every scenario (|diff| < 0.001).

After recalibration, 90% coverage is 0.91 for direct and 0.94 for VMC in every scenario. The table supports three points:

1. **Scenario C is why the bar is set after recalibration.** A method can look much better raw purely because it is less overconfident. Once a two-parameter correction is applied to both, the apparent advantage disappears.
2. **Scenario A shows a hidden cost of decomposition.** The forecaster's input errors share a bias that it fails to report as a correlation. Sampling the inputs as independent then makes VMC more overconfident than direct elicitation (0.52 vs 0.61 coverage). Eliciting correlations is not decoration.
3. **Power.** With 300 test items, H1 is detected every time when VMC cuts error by 20%, but only 30% of the time when it cuts error by 10% (40 replicates each). A 10% effect needs the full 522-item test split.

The control behind H6 matters for the live run. If VMC wins on H1 but not on H6, the gain comes from making the model decompose, not from the simulation.

Ensembles came out slightly worse than single runs in the simulation (H4 > 0). That is an artifact of the simulator: its ensemble members add noise without adding information. A real LLM's samples may behave differently.

## Design choices, briefly

- **Quantiles, not discrete probabilities.** Five quantiles per input is the standard format in structured expert judgment (Cooke, 1991; O'Hagan et al., 2006), and it can be scored directly.
- **Metalog fit in log space** (Keelin, 2016). It passes exactly through the elicited points and respects the zero bound. Tails beyond 5/95 are an assumption, not data: metalog tails are heavier than normal. The eval reruns every method with normal-score piecewise tails (S2) to check that the conclusion does not hinge on this choice.
- **Gaussian copula on Spearman correlations**, using Pearson = 2 sin(pi rho / 6). Impossible correlation sets are repaired by eigenvalue clipping, and the repair is reported.
- **Scrambled Sobol sequences** with randomized replicates, so every output carries a Monte Carlo standard error.
- **The formula an LLM writes is parsed into a restricted AST:** arithmetic, declared names and a short list of functions. It is never passed to `eval`.
- **Scoring on log10:** CRPS, pinball loss, coverage, interval score, PIT, Cooke calibration, and the paper's fp_score.
- **Recalibration fitted on the calibration split only:** affine for CRPS, conformalized quantile regression for coverage (Romano et al., 2019).
- **Failures are counted, not dropped quietly.** The complete-case analysis is preregistered, and failure rates are reported per method.
- **Temperature.** The current Anthropic SDK has no temperature parameter. Single runs are one default sample, and the run metadata records this.

## Layout

```
vmc/            library: quantiles, formula, sampling, model, engine, scoring, recalibrate, backends, prompts, elicit, cli
eval/           run_eval.py, analyze.py, PREREGISTRATION.md
scripts/        audit_fermi.py, synthetic_study.py
tests/          analytic and synthetic-truth tests
data/           fermi_audit.json (ids and flags only)
results/        synthetic study reports and summary
REVIEW_PROMPT.md  prompt for an independent LLM review
```

## References

Cooke, R. M. (1991). *Experts in uncertainty: Opinion and subjective probability in science*. Oxford University Press.

Epstein, E. L., Winnicki, J., Sornwanee, T., & Dwaraknath, R. (2025). *LLMs are overconfident: Evaluating confidence interval calibration with FermiEval* (arXiv:2510.26995). arXiv. https://arxiv.org/abs/2510.26995

Hanea, A. M., & Nane, G. F. (2021). An in-depth perspective on the classical model. In A. M. Hanea, G. F. Nane, T. Bedford, & S. French (Eds.), *Expert judgement in risk and decision analysis*. Springer.

Kalyan, A., Kumar, A., Chandrasekaran, A., Sabharwal, A., & Clark, P. (2021). How much coffee was consumed during EMNLP 2019? Fermi problems: A new reasoning challenge for AI. In *Proceedings of the 2021 Conference on Empirical Methods in Natural Language Processing*. Association for Computational Linguistics.

Keelin, T. W. (2016). The metalog distributions. *Decision Analysis, 13*(4), 243-277. https://doi.org/10.1287/deca.2016.0338

O'Hagan, A., Buck, C. E., Daneshkhah, A., Eiser, J. R., Garthwaite, P. H., Jenkinson, D. J., Oakley, J. E., & Rakow, T. (2006). *Uncertain judgements: Eliciting experts' probabilities*. Wiley.

Romano, Y., Patterson, E., & Candes, E. J. (2019). Conformalized quantile regression. In *Advances in Neural Information Processing Systems 32*.

Zhang, J., Yu, S., Chong, D., Sicilia, A., Tomz, M. R., Manning, C. D., & Shi, W. (2025). *Verbalized sampling: How to mitigate mode collapse and unlock LLM diversity* (arXiv:2510.01171). arXiv. https://arxiv.org/abs/2510.01171
