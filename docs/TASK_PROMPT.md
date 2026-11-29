# Task prompt (the deeper version)

Build Verbalized Monte Carlo (VMC) as a research-grade Python package, and treat it as a testable hypothesis: decomposing a numeric estimation question into sub-quantities, eliciting a 5-quantile distribution for each from an LLM, and combining them by Monte Carlo gives better-calibrated predictive distributions than eliciting an interval directly.

1. Start from the raw allenai/fermi realFP JSON. Recompute every annotated program with units, flag items whose stated answer disagrees with its own program by more than 10x, and freeze calibration and test splits before any model call.
2. Fit elicited quantiles with a metalog in log space. Elicit rank correlations between sub-quantities, sample through a Gaussian copula with scrambled Sobol QMC, and report the Monte Carlo standard error.
3. Score in log10 space with CRPS, pinball loss, 50% and 90% coverage, PIT and Cooke calibration, plus fp_score for point estimates.
4. Compare direct point, direct quantiles, VMC and a VMC ensemble, each before and after split-conformal recalibration. Direct quantiles plus conformal is the bar.
5. Validate independently of any model with analytic tests, synthetic-truth recovery and paired bootstrap CIs, and commit the analysis plan first.
6. Cache every LLM call for exact replay.

Report plainly what was run and what was not.

Added during the build: a control (`vmc_self`) in which the decomposition reply also gives the model's own final quantiles. This separates the effect of the simulation from the effect of the decomposition reasoning.
