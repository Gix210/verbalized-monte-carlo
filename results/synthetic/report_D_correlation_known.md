Expected: H3 negative: honoring the true correlation widens VMC toward calibration and lowers raw CRPS.

# VMC evaluation report

Backend `sim:D_correlation_known`, prompt version `synthetic`, ensemble k=5.
Items: 110 calibration, 326 test. Scores are on log10 of the answer; lower CRPS is better.

## Primary result (H1)

**no difference detected between VMC and direct elicitation** after recalibrating both: mean CRPS difference (VMC minus direct) -0.0034, 95% CI [-0.0380, +0.0323], n=326. Negative favors VMC. The rule fixed in advance: VMC "works" only if this whole interval is below 0.

Every other reading below gives the same verdict.

| reading of H1 | n | mean diff | 95% CI | verdict |
|---|---|---|---|---|
| all items (primary) | 326 | -0.0034 | [-0.0380, +0.0323] | no difference detected |
| items where both methods answered | 326 | -0.0034 | [-0.0380, +0.0323] | no difference detected |
| complete case (rule as first registered) | 326 | -0.0034 | [-0.0380, +0.0323] | no difference detected |
| piecewise tails on both sides | 326 | -0.0034 | [-0.0380, +0.0323] | no difference detected |
| without suspect labels | 262 | -0.0001 | [-0.0407, +0.0406] | no difference detected |

Item by item: VMC scored better on 180, direct on 146, ties 0 (sign test p = 0.0674). Median difference -0.0191 [-0.0314, +0.0016].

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

VMC simulations: 0.00% of draws dropped on average (not finite or not positive); 0.0% of items lost more than 1% of draws; 100.0% of decompositions stated at least one correlation; correlation matrix repaired in 0.0%; warnings in 0.0%.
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
| vmc | 0.344 | 0.253 | 0.30 | 0.62 | 1.00 | 7.37e-40 | 0.850 | 0 |
| vmc+recal | 0.329 | 0.235 | 0.52 | 0.91 | 1.91 | 0.00649 | 0.848 | 0 |
| vmc_ind | 0.358 | 0.271 | 0.24 | 0.50 | 0.79 | 5.96e-72 | 0.850 | 0 |
| vmc_ind+recal | 0.329 | 0.235 | 0.52 | 0.91 | 1.91 | 0.00825 | 0.848 | 0 |
| vmc_self | 0.345 | 0.254 | 0.30 | 0.61 | 0.99 | 4.47e-42 | 0.850 | 0 |
| vmc_self+recal | 0.329 | 0.236 | 0.52 | 0.91 | 1.91 | 0.00825 | 0.848 | 0 |
| vmc_pw | 0.345 | 0.253 | 0.30 | 0.61 | 0.99 | 2.79e-41 | 0.850 | 0 |
| vmc_pw+recal | 0.329 | 0.235 | 0.52 | 0.91 | 1.91 | 0.00649 | 0.848 | 0 |
| vmc_ens | 0.346 | 0.246 | 0.34 | 0.66 | 1.09 | 3.88e-29 | 0.848 | 0 |
| vmc_ens+recal | 0.335 | 0.234 | 0.55 | 0.90 | 1.89 | 0.00921 | 0.846 | 0 |

Direct point estimate: fp_score 0.847, median |log10 error| 0.382.

Recalibrated coverage uses split-conformal (CQR) intervals; recalibrated CRPS uses the affine fit. CRPS is computed from 99 quantiles and reads about 1% high for every method.

## Preregistered contrasts (paired bootstrap, 10,000 resamples)

| contrast | n | mean diff (a - b) | 95% CI | p | p (Holm) | complete case: n, mean diff, 95% CI |
|---|---|---|---|---|---|---|
| H1 primary: VMC vs direct, both recalibrated, CRPS | 326 | -0.0034 | [-0.0380, +0.0323] | 0.8654 | primary | 326, -0.0034, [-0.0380, +0.0323] |
| H2: VMC vs direct, raw, CRPS | 326 | -0.0066 | [-0.0529, +0.0395] | 0.7958 | 1.0000 | 326, -0.0066, [-0.0529, +0.0395] |
| H3: copula vs independence (same elicitation), raw, CRPS | 326 | -0.0139 | [-0.0160, -0.0119] | 0.0001 | 0.0007 | 326, -0.0139, [-0.0160, -0.0119] |
| H4: VMC ensemble vs VMC single, recalibrated, CRPS | 326 | +0.0058 | [+0.0014, +0.0102] | 0.0070 | 0.0350 | 326, +0.0058, [+0.0014, +0.0102] |
| H5: VMC ensemble vs direct ensemble, recalibrated, CRPS | 326 | -0.0004 | [-0.0360, +0.0359] | 0.9942 | 1.0000 | 326, -0.0004, [-0.0360, +0.0359] |
| H6: simulation vs model's own combination (same reply), recalibrated, CRPS | 326 | -0.0001 | [-0.0004, +0.0002] | 0.6350 | 1.0000 | 326, -0.0001, [-0.0004, +0.0002] |
| S1: VMC vs direct, raw, 90% coverage | 326 | -0.0123 | [-0.0859, +0.0613] | 0.7826 | 1.0000 | 326, -0.0123, [-0.0859, +0.0613] |
| S2: metalog vs piecewise tails (VMC), raw, CRPS | 326 | -0.0003 | [-0.0004, -0.0003] | 0.0001 | 0.0007 | 326, -0.0003, [-0.0004, -0.0003] |

Negative CRPS differences favor method a. For coverage, closer to 0.90 is better, so read S1 with the table. Intervals reflect the test items only; the recalibration fit is held fixed.

## Recalibration fitted on the calibration split

- dq: shift +0.05, scale x2.28, CQR90 pad 0.60, CQR50 pad 0.27, fitted on 110 items
- dq_pw: shift +0.05, scale x2.28, CQR90 pad 0.60, CQR50 pad 0.27, fitted on 110 items
- dq_ens: shift +0.05, scale x2.02, CQR90 pad 0.58, CQR50 pad 0.26, fitted on 110 items
- vmc: shift -0.10, scale x1.96, CQR90 pad 0.45, CQR50 pad 0.22, fitted on 110 items
- vmc_ind: shift -0.10, scale x2.51, CQR90 pad 0.56, CQR50 pad 0.27, fitted on 110 items
- vmc_self: shift -0.10, scale x2.02, CQR90 pad 0.46, CQR50 pad 0.23, fitted on 110 items
- vmc_pw: shift -0.10, scale x1.96, CQR90 pad 0.46, CQR50 pad 0.22, fitted on 110 items
- vmc_ens: shift -0.10, scale x1.78, CQR90 pad 0.40, CQR50 pad 0.21, fitted on 110 items

## Exploratory: VMC minus direct (recalibrated CRPS) by decomposition depth of the annotated program

- 2 facts (n=231): -0.0007 [-0.0414, +0.0404]
- 3 facts (n=68): +0.0047 [-0.0780, +0.0897]
- 4+ facts (n=27): -0.0471 [-0.1358, +0.0429]

## Contamination probe

Share of direct point estimates within 1.2% of the stated label: 0.9%. Among labels with three or more significant digits (n=170), where a chance match is unlikely: 1.2%. Among rounder labels (n=156): 0.6%. A high share on the non-round labels suggests the model has seen the dataset. Recalled answers would help the direct methods more than VMC.

## PIT histograms (10 bins, raw)

- dq: [79, 28, 19, 18, 17, 8, 31, 20, 22, 84]
- dq_pw: [79, 28, 20, 17, 17, 8, 31, 20, 23, 83]
- dq_ens: [71, 29, 22, 19, 15, 22, 20, 27, 22, 79]
- vmc: [83, 24, 19, 17, 24, 15, 23, 15, 23, 83]
- vmc_ind: [101, 15, 19, 12, 20, 13, 14, 18, 20, 94]
- vmc_self: [84, 24, 18, 17, 24, 15, 23, 15, 22, 84]
- vmc_pw: [83, 24, 19, 17, 24, 15, 23, 15, 23, 83]
- vmc_ens: [75, 27, 20, 22, 19, 19, 27, 20, 21, 76]
