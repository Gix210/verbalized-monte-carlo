# Review prompt

Paste everything below the line into another LLM, and attach the repository zip (or give it the files). It works best with a model that can run code.

---

You are reviewing a research codebase called **Verbalized Monte Carlo (VMC)**. Your job is to find what is wrong with it, not to summarize it or praise it. Assume there are errors and that the author missed some. A review that finds nothing is a failed review unless you show the checks you ran.

## What the project claims

1. VMC has an LLM decompose a numeric estimation question into inputs. For each input it elicits 5 quantiles (5/25/50/75/95) and Spearman correlations, fits each input with a metalog in log space, combines them through a Gaussian copula and scrambled Sobol sampling, and returns a predictive distribution.
2. The eval tests whether VMC gives better-calibrated distributions than direct 5-quantile elicitation **after both are recalibrated** on a held-out calibration split. This is because direct LLM intervals are known to be overconfident and fixable by conformal methods (Epstein et al., 2025, arXiv:2510.26995).
3. The data comes from the allenai/fermi realFP dataset after a label audit (`scripts/audit_fermi.py`). The audit recomputes every annotated program with units and keeps only items whose stated answer agrees with its own program within 10x.
4. The analysis plan is preregistered in `eval/PREREGISTRATION.md`: 9 methods, a primary hypothesis H1, secondary contrasts with Holm correction, and paired bootstrap CIs.
5. A synthetic study (`scripts/synthetic_study.py`) plants known effects with a simulated forecaster, and the harness recovers them. The results are in `results/synthetic/` and the README.
6. No live LLM run has been done yet.

## What to do

Work through these in order. For each one, say what you checked, how you checked it (code you ran, a derivation, a citation), and what you found.

1. **Run the tests** (`pip install ".[dev,eval]" && pytest -q`). Then look for tests that would pass even if the code were wrong: tolerances too loose, tests of tautologies, or tests that check the implementation against itself instead of against an independent truth.
2. **Check the math against primary sources, not the docstrings:**
   - The sorted-sample CRPS identity in `vmc/scoring.py`, and the quantile-grid CRPS in `vmc/recalibrate.py`. What bias comes from ignoring the outer 1% tails, and does it differ between narrow and wide forecasts?
   - Cooke's calibration score: bins, degrees of freedom, and the likelihood-ratio statistic.
   - The Spearman-to-Pearson conversion for a Gaussian copula, and whether the eigenvalue clipping in `vmc/sampling.py` distorts elicited correlations in ways that matter.
   - The 5-term metalog basis and the feasibility check in `vmc/quantiles.py` (Keelin, 2016).
   - The conformalized quantile regression quantile index (Romano et al., 2019), including the finite-sample correction.
   - The Holm procedure and the paired bootstrap p-value in `eval/analyze.py`.
3. **Look for design flaws that bias the comparison between VMC and direct elicitation:**
   - Prompt asymmetry: the decomposition prompt makes the model reason more. Does the `vmc_self` control (H6) isolate the simulation step, or is something still confounded? Is a chain-of-thought direct baseline missing?
   - Complete-case analysis: if VMC fails more often on hard items, how does dropping those items bias H1? Propose a better rule.
   - Dropping non-positive or non-finite simulated draws (`vmc/engine.py`) truncates the output distribution. When does this matter?
   - Defaulting `lower_bound` to 0 when the model omits it.
   - The grid bounds of the affine recalibration (scale 0.5 to 20, shift ±1.5 in log10). Can the optimum sit on a bound?
   - The linear pool in `vmc/elicit.py` clamps beyond the 1st and 99th percentiles.
   - Leakage between the calibration and test splits in any form, including the recalibration fits.
4. **Audit the audit.** Re-run `scripts/audit_fermi.py` on the raw dataset and spot-check 20 random "consistent" items by hand for factually wrong facts (like test:0's golf ball volume). Estimate the label error rate and its effect on power.
5. **Stress the synthetic study.** It can only validate the harness if the simulated forecaster resembles a real LLM in the ways that matter. Which of its assumptions (independent methods' errors, ensemble jitter, multiplicative structure, all-positive quantities) could make the harness look better than it is? Write one adversarial scenario where the harness should reach a known verdict, run it, and report whether it does.
6. **Check reproducibility.** Does the cache key in `vmc/backends.py` cover everything that changes a reply? What happens when the provider changes a model behind the same name? The installed Anthropic SDK has no `temperature` parameter: does the code handle that correctly, and what does it do to the meaning of H4 and H5?
7. **Check safety and robustness.** Try to make `vmc/formula.py` execute anything other than arithmetic. Feed malformed LLM replies through `vmc/elicit.py` and see whether failures are counted or silently dropped.
8. **Judge the conclusions.** Are the claims in the README and the preregistration supported by what was actually run? Flag every sentence that overstates.

## Output format

Start with a table of findings:

| # | severity (critical / major / minor) | file:line | finding | evidence (command, derivation or source) | suggested fix |

- **Critical:** the result could be wrong in sign or significance.
- **Major:** it biases an estimate or weakens a conclusion.
- **Minor:** everything else.

Then add:
- the checks you ran that found nothing wrong
- your verdict on whether the preregistered design can answer its own question, and the single change that would most improve it

Be concrete. "Consider adding more tests" is not a finding. "`test_mc_standard_error_is_honest` only asserts 0 < se < 0.01, so a standard error 10x too small would pass" is.
