Expected: H1 over all items must NOT say VMC is better. The complete-case reading drops the hard items VMC failed on and is expected to lean the wrong way; the report must mark H1 as not robust or as worse.

# VMC evaluation report

Backend `sim:E_selective_failure`, prompt version `synthetic`, ensemble k=5.
Items: 110 calibration, 326 test. Scores are on log10 of the answer; lower CRPS is better.

## Primary result (H1)

**VMC is worse than direct elicitation** after recalibrating both: mean CRPS difference (VMC minus direct) +0.7026, 95% CI [+0.5057, +0.9281], n=326. Negative favors VMC. The rule fixed in advance: VMC "works" only if this whole interval is below 0.

**Not robust.** These readings give a different verdict: items where both methods answered; complete case (rule as first registered). When the readings that drop failed forecasts disagree with the primary one, the result depends on how often a method fails, not only on how good its forecasts are.

| reading of H1 | n | mean diff | 95% CI | verdict |
|---|---|---|---|---|
| all items (primary) | 326 | +0.7026 | [+0.5057, +0.9281] | VMC is worse |
| items where both methods answered | 237 | -0.0128 | [-0.0625, +0.0394] | no difference detected |
| complete case (rule as first registered) | 237 | -0.0143 | [-0.0636, +0.0378] | no difference detected |
| piecewise tails on both sides | 326 | +0.7026 | [+0.5057, +0.9281] | VMC is worse |
| without suspect labels | 262 | +0.6079 | [+0.4061, +0.8409] | VMC is worse |

Item by item: VMC scored better on 156, direct on 170, ties 0 (sign test p = 0.4716). Median difference +0.0152 [-0.0257, +0.0605].

## Failure rates (share of items where the method produced no valid forecast)

A failed forecast is scored with the fallback (the spread of the calibration answers, 90% width 23.5 orders of magnitude).

| method | all items | calibration | test | needed a second attempt | values repaired |
|---|---|---|---|---|---|
| point | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| dq | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| dq_pw | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| dq_ens | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| vmc | 25.7% | 20.9% | 27.3% | 25.7% | 0.0% |
| vmc_ind | 25.7% | 20.9% | 27.3% | 25.7% | 0.0% |
| vmc_self | 25.7% | 20.9% | 27.3% | 25.7% | 0.0% |
| vmc_pw | 25.7% | 20.9% | 27.3% | 25.7% | 0.0% |
| vmc_ens | 25.7% | 20.9% | 27.3% | 0.0% | 0.0% |

VMC simulations: 0.00% of draws dropped on average (not finite or not positive); 0.0% of items lost more than 1% of draws; 0.0% of decompositions stated at least one correlation; correlation matrix repaired in 0.0%; warnings in 0.0%.
dq_ens: 5.00 valid members per item on average (of 5).
vmc_ens: 3.72 valid members per item on average (of 5).

## Scores on the test split, all items

| method | CRPS mean | CRPS median | cov50 | cov90 | median 90% width | Cooke cal. | fp_score | fallback used |
|---|---|---|---|---|---|---|---|---|
| dq | 0.419 | 0.284 | 0.29 | 0.63 | 0.99 | 8.42e-37 | 0.818 | 0 |
| dq+recal | 0.396 | 0.283 | 0.60 | 0.91 | 2.25 | 0.0942 | 0.818 | 0 |
| dq_pw | 0.419 | 0.283 | 0.29 | 0.63 | 0.99 | 8.42e-37 | 0.818 | 0 |
| dq_pw+recal | 0.396 | 0.283 | 0.60 | 0.91 | 2.25 | 0.0942 | 0.818 | 0 |
| dq_ens | 0.418 | 0.282 | 0.29 | 0.65 | 1.13 | 5.25e-32 | 0.816 | 0 |
| dq_ens+recal | 0.399 | 0.282 | 0.59 | 0.92 | 2.35 | 0.355 | 0.816 | 0 |
| vmc | 1.122 | 0.321 | 0.29 | 0.63 | 0.55 | 3.47e-37 | 0.679 | 89 |
| vmc+recal | 1.098 | 0.281 | 0.50 | 0.92 | 1.72 | 0.559 | 0.679 | 89 |
| vmc_ind | 1.122 | 0.321 | 0.29 | 0.63 | 0.55 | 3.47e-37 | 0.679 | 89 |
| vmc_ind+recal | 1.098 | 0.281 | 0.50 | 0.92 | 1.72 | 0.559 | 0.679 | 89 |
| vmc_self | 1.113 | 0.300 | 0.33 | 0.70 | 0.69 | 1.65e-21 | 0.679 | 89 |
| vmc_self+recal | 1.099 | 0.280 | 0.50 | 0.92 | 1.72 | 0.559 | 0.679 | 89 |
| vmc_pw | 1.123 | 0.322 | 0.29 | 0.62 | 0.55 | 1.21e-38 | 0.679 | 89 |
| vmc_pw+recal | 1.098 | 0.281 | 0.50 | 0.92 | 1.72 | 0.559 | 0.679 | 89 |
| vmc_ens | 1.119 | 0.301 | 0.32 | 0.70 | 0.78 | 2.46e-21 | 0.678 | 89 |
| vmc_ens+recal | 1.103 | 0.288 | 0.50 | 0.91 | 1.83 | 0.539 | 0.678 | 89 |

Direct point estimate: fp_score 0.818, median |log10 error| 0.432.

Recalibrated coverage uses split-conformal (CQR) intervals; recalibrated CRPS uses the affine fit. CRPS is computed from 99 quantiles and reads about 1% high for every method.

## Preregistered contrasts (paired bootstrap, 10,000 resamples)

| contrast | n | mean diff (a - b) | 95% CI | p | p (Holm) | complete case: n, mean diff, 95% CI |
|---|---|---|---|---|---|---|
| H1 primary: VMC vs direct, both recalibrated, CRPS | 326 | +0.7026 | [+0.5057, +0.9281] | 0.0001 | primary | 237, -0.0143, [-0.0636, +0.0378] |
| H2: VMC vs direct, raw, CRPS | 326 | +0.7029 | [+0.5032, +0.9314] | 0.0001 | 0.0007 | 237, +0.0053, [-0.0628, +0.0763] |
| H3: copula vs independence (same elicitation), raw, CRPS | 326 | +0.0000 | [+0.0000, +0.0000] | 1.0000 | 1.0000 | 237, +0.0000, [+0.0000, +0.0000] |
| H4: VMC ensemble vs VMC single, recalibrated, CRPS | 326 | +0.0047 | [+0.0000, +0.0097] | 0.0486 | 0.1944 | 237, +0.0065, [+0.0002, +0.0132] |
| H5: VMC ensemble vs direct ensemble, recalibrated, CRPS | 326 | +0.7046 | [+0.5077, +0.9308] | 0.0001 | 0.0007 | 237, -0.0127, [-0.0645, +0.0418] |
| H6: simulation vs model's own combination (same reply), recalibrated, CRPS | 326 | -0.0001 | [-0.0003, +0.0001] | 0.3990 | 1.0000 | 237, -0.0001, [-0.0004, +0.0001] |
| S1: VMC vs direct, raw, 90% coverage | 326 | +0.0000 | [-0.0736, +0.0736] | 1.0000 | 1.0000 | 237, -0.1350, [-0.2194, -0.0506] |
| S2: metalog vs piecewise tails (VMC), raw, CRPS | 326 | -0.0004 | [-0.0005, -0.0003] | 0.0001 | 0.0007 | 237, -0.0005, [-0.0006, -0.0004] |

Negative CRPS differences favor method a. For coverage, closer to 0.90 is better, so read S1 with the table. Intervals reflect the test items only; the recalibration fit is held fixed.

## Recalibration fitted on the calibration split

- dq: shift +0.05, scale x2.28, CQR90 pad 0.63, CQR50 pad 0.29, fitted on 110 items
- dq_pw: shift +0.05, scale x2.28, CQR90 pad 0.63, CQR50 pad 0.29, fitted on 110 items
- dq_ens: shift +0.05, scale x2.08, CQR90 pad 0.61, CQR50 pad 0.28, fitted on 110 items
- vmc: shift -0.05, scale x2.59, CQR90 pad 0.59, CQR50 pad 0.21, fitted on 87 items
- vmc_ind: shift -0.05, scale x2.59, CQR90 pad 0.59, CQR50 pad 0.21, fitted on 87 items
- vmc_self: shift -0.05, scale x2.08, CQR90 pad 0.52, CQR50 pad 0.17, fitted on 87 items
- vmc_pw: shift -0.05, scale x2.59, CQR90 pad 0.59, CQR50 pad 0.21, fitted on 87 items
- vmc_ens: shift -0.05, scale x2.15, CQR90 pad 0.53, CQR50 pad 0.16, fitted on 87 items

## Exploratory: VMC minus direct (recalibrated CRPS) by decomposition depth of the annotated program

- 2 facts (n=231): +0.8145 [+0.5662, +1.1001]
- 3 facts (n=68): +0.5057 [+0.1782, +0.9385]
- 4+ facts (n=27): +0.2413 [+0.0114, +0.5305]

## Contamination probe

Share of direct point estimates within 1.2% of the stated label: 0.9%. Among labels with three or more significant digits (n=170), where a chance match is unlikely: 1.2%. Among rounder labels (n=156): 0.6%. A high share on the non-round labels suggests the model has seen the dataset. Recalled answers would help the direct methods more than VMC.

## PIT histograms (10 bins, raw)

- dq: [79, 28, 19, 18, 17, 8, 31, 20, 22, 84]
- dq_pw: [79, 28, 20, 17, 17, 8, 31, 20, 23, 83]
- dq_ens: [74, 27, 22, 19, 15, 19, 22, 26, 22, 80]
- vmc: [84, 17, 32, 19, 23, 16, 20, 15, 26, 74]
- vmc_ind: [84, 17, 32, 19, 23, 16, 20, 15, 26, 74]
- vmc_self: [71, 24, 29, 25, 26, 17, 25, 17, 24, 68]
- vmc_pw: [84, 17, 32, 19, 23, 16, 20, 15, 25, 75]
- vmc_ens: [71, 23, 31, 29, 18, 20, 25, 18, 29, 62]
