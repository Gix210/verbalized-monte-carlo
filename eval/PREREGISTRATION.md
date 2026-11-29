# Preregistration: does decomposition plus Monte Carlo calibrate LLM uncertainty better than direct elicitation?

Written 2026-11-28, before any LLM forecast was collected. Commit this file (and its git hash) before the first confirmatory run. Any change after that is listed under "Deviations" with a date and a reason.

## Question

When an LLM estimates an uncertain quantity, does Verbalized Monte Carlo (decompose into inputs, elicit 5 quantiles per input with rank correlations, combine by simulation) produce better predictive distributions than eliciting 5 quantiles for the answer directly?

Prior work sets the bar. On Fermi-style problems, LLM intervals are badly overconfident, and split-conformal recalibration repairs coverage (Epstein et al., 2025). So the primary comparison is made **after** recalibration on both sides. Being less overconfident before recalibration is a weaker claim, because a two-parameter fix gives that to any method.

## Data

- Source: allenai/fermi realFP (Kalyan et al., 2021), raw JSON.
- Audit (`scripts/audit_fermi.py`): each annotated program is recomputed with units. Items are kept only if the stated answer agrees with its own program within a factor of 10 (`consistent`) and the program has at least 2 facts (`decomposable`). 819 items pass: 297 calibration, 522 test.
- Limitation: the audit catches arithmetic and unit errors, not wrong facts. For example, test:0 uses a golf ball volume of 4e-5 km³ and is internally consistent. Label noise of this kind penalizes every method equally in expectation and lowers power. Median CRPS is reported as a robustness check.
- Frozen splits: official train+val → calibration, official test → test. Sampled with seed 20261128: 150 calibration items and 300 test items.
- Contamination: the dataset is public since 2021 and is probably in the training data. Two mitigations: (a) the exact-match probe in the report, and (b) a holdout of questions written after the model's training cutoff (`--holdout`), analyzed separately with the same recalibration.

## Methods (all prompts in `vmc/prompts.py`, version 2026-11-28.2)

| id | description |
|---|---|
| point | direct point estimate, T=0 |
| dq | direct 5-quantile elicitation, T=0, metalog fit (log space) |
| dq_pw | same reply as dq, piecewise normal-score tails |
| dq_ens | 5 direct elicitations at T=1, linear pool |
| vmc | decomposition at T=0, Gaussian copula with elicited Spearman correlations, scrambled Sobol, 16,384 draws |
| vmc_ind | same reply as vmc, inputs forced independent |
| vmc_self | same reply as vmc, the model's own quantiles for the answer, with no simulation |
| vmc_pw | same reply as vmc, piecewise tails |
| vmc_ens | 5 decompositions at T=1, linear pool |

The direct and decomposition prompts share the calibration instruction word for word.

Temperature note: the installed Anthropic SDK (2.14) no longer accepts a `temperature` argument. For Anthropic models, "T=0" therefore means one sample at default sampling, and the ensemble is 5 further samples at default sampling. The run metadata records `temperature_supported`. The single-versus-ensemble contrasts (H4, H5) still compare 1 sample against a pool of 5.

## Scoring

Everything is scored on log10 of the answer. The primary metric is mean CRPS, computed from 99 quantiles. Secondary metrics are 50% and 90% coverage, the 90% interval score, Cooke's calibration score (5/50/95), PIT histograms, median |log10 error| and fp_score.

Recalibration is fitted on the calibration split only:
- an affine transform of each method's log10 quantiles, fitted to minimize CRPS; this is used for CRPS
- conformalized quantile regression; this is used for coverage

## Hypotheses and tests

The test is a paired bootstrap over test items, with 10,000 resamples and a two-sided 95% CI.

- **H1 (primary, unadjusted):** recalibrated CRPS(vmc) < recalibrated CRPS(dq).
- H2: raw CRPS(vmc) < raw CRPS(dq).
- H3: raw CRPS(vmc) < raw CRPS(vmc_ind), on the same elicitation.
- H4: recalibrated CRPS(vmc_ens) < recalibrated CRPS(vmc).
- H5: recalibrated CRPS(vmc_ens) < recalibrated CRPS(dq_ens).
- H6: recalibrated CRPS(vmc) < recalibrated CRPS(vmc_self). Both come from the same reply, so this isolates the simulation step from the decomposition reasoning. If H1 holds and H6 does not, the gain comes from making the model decompose, not from Monte Carlo.
- S1: raw 90% coverage of vmc vs dq.
- S2: metalog vs piecewise tails.

H2 through H6, S1 and S2 are Holm-adjusted as a family. The analysis by number of program facts is exploratory.

**Decision rule:** VMC "works" only if the H1 CI lies entirely below 0. If H2 is significant and H1 is not, the conclusion is that VMC's raw calibration advantage is fully replicated by recalibrating direct elicitation.

## Power (from `scripts/synthetic_study.py`, 40 replicates each)

These figures come from simulated forecasters with direct error sd 0.6 (log10) and spread understated by half. H1 is detected:
- 100% of the time with 300 test items when VMC cuts error sd by 20%
- 30% of the time when it cuts error sd by 10%

The simulation treats the two methods' errors as independent within an item. Real errors are likely positively correlated, which helps a paired test, so these power figures are conservative. Detecting a 10% gain would need the full 522-item test split.

## Exclusions

An item is excluded from the complete-case analysis if any method fails to produce a valid forecast: a parse failure after one retry, invalid quantiles after repair, or more than half of the simulated draws non-finite. Failure rates per method are always reported. A method that fails much more often than the others is a finding in itself, not something to clean away.

## Deviations

(none yet)
