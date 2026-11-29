Expected: H1 negative (VMC better) with CI excluding 0.

# VMC evaluation report

Backend `sim:B_vmc_more_accurate`, prompt version `synthetic`, ensemble k=5.
Items: 110 calibration, 326 test. Scores are on log10 of the answer; lower CRPS is better.

## Primary result (H1)

**VMC is better than direct elicitation** after recalibrating both: mean CRPS difference (VMC minus direct) -0.1038, 95% CI [-0.1337, -0.0743], n=326. Negative favors VMC. The rule fixed in advance: VMC "works" only if this whole interval is below 0.

Every other reading below gives the same verdict.

| reading of H1 | n | mean diff | 95% CI | verdict |
|---|---|---|---|---|
| all items (primary) | 326 | -0.1038 | [-0.1337, -0.0743] | VMC is better |
| items where both methods answered | 326 | -0.1038 | [-0.1337, -0.0743] | VMC is better |
| complete case (rule as first registered) | 326 | -0.1038 | [-0.1337, -0.0743] | VMC is better |
| piecewise tails on both sides | 326 | -0.1039 | [-0.1338, -0.0743] | VMC is better |
| without suspect labels | 262 | -0.0968 | [-0.1314, -0.0631] | VMC is better |

Item by item: VMC scored better on 232, direct on 94, ties 0 (sign test p = 0.0000). Median difference -0.0705 [-0.0873, -0.0588].

## Failure rates (share of items where the method produced no valid forecast)

A failed forecast is scored with the fallback (the spread of the calibration answers, 90% width 23.5 orders of magnitude).

| method | all items | calibration | test | needed a second attempt | values repaired |
|---|---|---|---|---|---|
| point | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| dq | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| dq_pw | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| dq_ens | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| vmc | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| vmc_ind | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| vmc_self | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| vmc_pw | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| vmc_ens | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |

VMC simulations: 0.00% of draws dropped on average (not finite or not positive); 0.0% of items lost more than 1% of draws; 0.0% of decompositions stated at least one correlation; correlation matrix repaired in 0.0%; warnings in 0.0%.
dq_ens: 5.00 valid members per item on average (of 5).
vmc_ens: 5.00 valid members per item on average (of 5).

## Scores on the test split, all items

| method | CRPS mean | CRPS median | cov50 | cov90 | median 90% width | Cooke cal. | fp_score | fallback used |
|---|---|---|---|---|---|---|---|---|
| dq | 0.351 | 0.244 | 0.29 | 0.63 | 0.99 | 8.42e-37 | 0.847 | 0 |
| dq+recal | 0.332 | 0.248 | 0.59 | 0.92 | 2.19 | 0.0932 | 0.847 | 0 |
| dq_pw | 0.351 | 0.244 | 0.29 | 0.63 | 0.99 | 8.42e-37 | 0.847 | 0 |
| dq_pw+recal | 0.333 | 0.248 | 0.59 | 0.92 | 2.19 | 0.0932 | 0.847 | 0 |
| dq_ens | 0.350 | 0.242 | 0.29 | 0.66 | 1.08 | 3.39e-30 | 0.846 | 0 |
| dq_ens+recal | 0.335 | 0.244 | 0.60 | 0.93 | 2.23 | 0.406 | 0.846 | 0 |
| vmc | 0.251 | 0.190 | 0.24 | 0.50 | 0.55 | 5.96e-72 | 0.895 | 0 |
| vmc+recal | 0.229 | 0.164 | 0.52 | 0.91 | 1.34 | 0.0691 | 0.894 | 0 |
| vmc_ind | 0.251 | 0.190 | 0.24 | 0.50 | 0.55 | 5.96e-72 | 0.895 | 0 |
| vmc_ind+recal | 0.229 | 0.164 | 0.52 | 0.91 | 1.34 | 0.0691 | 0.894 | 0 |
| vmc_self | 0.242 | 0.178 | 0.30 | 0.61 | 0.69 | 4.47e-42 | 0.895 | 0 |
| vmc_self+recal | 0.229 | 0.164 | 0.52 | 0.91 | 1.34 | 0.0414 | 0.894 | 0 |
| vmc_pw | 0.251 | 0.190 | 0.24 | 0.49 | 0.55 | 7.53e-75 | 0.895 | 0 |
| vmc_pw+recal | 0.229 | 0.163 | 0.52 | 0.91 | 1.34 | 0.0718 | 0.894 | 0 |
| vmc_ens | 0.248 | 0.180 | 0.31 | 0.62 | 0.70 | 1.17e-39 | 0.892 | 0 |
| vmc_ens+recal | 0.236 | 0.167 | 0.52 | 0.89 | 1.29 | 0.0614 | 0.891 | 0 |

Direct point estimate: fp_score 0.847, median |log10 error| 0.382.

Recalibrated coverage uses split-conformal (CQR) intervals; recalibrated CRPS uses the affine fit. CRPS is computed from 99 quantiles and reads about 1% high for every method.

## Preregistered contrasts (paired bootstrap, 10,000 resamples)

| contrast | n | mean diff (a - b) | 95% CI | p | p (Holm) | complete case: n, mean diff, 95% CI |
|---|---|---|---|---|---|---|
| H1 primary: VMC vs direct, both recalibrated, CRPS | 326 | -0.1038 | [-0.1337, -0.0743] | 0.0001 | primary | 326, -0.1038, [-0.1337, -0.0743] |
| H2: VMC vs direct, raw, CRPS | 326 | -0.1002 | [-0.1411, -0.0603] | 0.0001 | 0.0007 | 326, -0.1002, [-0.1411, -0.0603] |
| H3: copula vs independence (same elicitation), raw, CRPS | 326 | +0.0000 | [+0.0000, +0.0000] | 1.0000 | 1.0000 | 326, +0.0000, [+0.0000, +0.0000] |
| H4: VMC ensemble vs VMC single, recalibrated, CRPS | 326 | +0.0074 | [+0.0029, +0.0120] | 0.0004 | 0.0016 | 326, +0.0074, [+0.0029, +0.0120] |
| H5: VMC ensemble vs direct ensemble, recalibrated, CRPS | 326 | -0.0991 | [-0.1299, -0.0687] | 0.0001 | 0.0007 | 326, -0.0991, [-0.1299, -0.0687] |
| H6: simulation vs model's own combination (same reply), recalibrated, CRPS | 326 | -0.0000 | [-0.0002, +0.0001] | 0.4226 | 0.8452 | 326, -0.0000, [-0.0002, +0.0001] |
| S1: VMC vs direct, raw, 90% coverage | 326 | -0.1288 | [-0.2025, -0.0552] | 0.0008 | 0.0024 | 326, -0.1288, [-0.2025, -0.0552] |
| S2: metalog vs piecewise tails (VMC), raw, CRPS | 326 | -0.0004 | [-0.0004, -0.0003] | 0.0001 | 0.0007 | 326, -0.0004, [-0.0004, -0.0003] |

Negative CRPS differences favor method a. For coverage, closer to 0.90 is better, so read S1 with the table. Intervals reflect the test items only; the recalibration fit is held fixed.

## Recalibration fitted on the calibration split

- dq: shift +0.05, scale x2.28, CQR90 pad 0.60, CQR50 pad 0.27, fitted on 110 items
- dq_pw: shift +0.05, scale x2.28, CQR90 pad 0.60, CQR50 pad 0.27, fitted on 110 items
- dq_ens: shift +0.05, scale x2.02, CQR90 pad 0.58, CQR50 pad 0.26, fitted on 110 items
- vmc: shift -0.05, scale x2.51, CQR90 pad 0.39, CQR50 pad 0.19, fitted on 110 items
- vmc_ind: shift -0.05, scale x2.51, CQR90 pad 0.39, CQR50 pad 0.19, fitted on 110 items
- vmc_self: shift -0.05, scale x2.02, CQR90 pad 0.32, CQR50 pad 0.16, fitted on 110 items
- vmc_pw: shift -0.05, scale x2.51, CQR90 pad 0.40, CQR50 pad 0.19, fitted on 110 items
- vmc_ens: shift -0.05, scale x1.90, CQR90 pad 0.30, CQR50 pad 0.14, fitted on 110 items

## Exploratory: VMC minus direct (recalibrated CRPS) by decomposition depth of the annotated program

- 2 facts (n=231): -0.1011 [-0.1362, -0.0667]
- 3 facts (n=68): -0.0996 [-0.1682, -0.0325]
- 4+ facts (n=27): -0.1373 [-0.2183, -0.0590]

## Contamination probe

Share of direct point estimates within 1.2% of the stated label: 0.9%. Among labels with three or more significant digits (n=170), where a chance match is unlikely: 1.2%. Among rounder labels (n=156): 0.6%. A high share on the non-round labels suggests the model has seen the dataset. Recalled answers would help the direct methods more than VMC.

## PIT histograms (10 bins, raw)

- dq: [79, 28, 19, 18, 17, 8, 31, 20, 22, 84]
- dq_pw: [79, 28, 20, 17, 17, 8, 31, 20, 23, 83]
- dq_ens: [71, 29, 22, 19, 15, 22, 20, 27, 22, 79]
- vmc: [101, 15, 19, 12, 20, 13, 14, 18, 20, 94]
- vmc_ind: [101, 15, 19, 12, 20, 13, 14, 18, 20, 94]
- vmc_self: [84, 24, 18, 17, 24, 15, 23, 15, 22, 84]
- vmc_pw: [101, 15, 19, 12, 20, 13, 14, 18, 18, 96]
- vmc_ens: [79, 25, 21, 20, 18, 17, 23, 24, 21, 78]
