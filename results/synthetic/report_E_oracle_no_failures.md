Expected: H1 positive (VMC worse over all items). This is the truth that scenario E must not hide.

# VMC evaluation report

Backend `sim:E_oracle_no_failures`, prompt version `synthetic`, ensemble k=5.
Items: 110 calibration, 326 test. Scores are on log10 of the answer; lower CRPS is better.

## Primary result (H1)

**VMC is worse than direct elicitation** after recalibrating both: mean CRPS difference (VMC minus direct) +0.1032, 95% CI [+0.0463, +0.1636], n=326. Negative favors VMC. The rule fixed in advance: VMC "works" only if this whole interval is below 0.

Every other reading below gives the same verdict.

| reading of H1 | n | mean diff | 95% CI | verdict |
|---|---|---|---|---|
| all items (primary) | 326 | +0.1032 | [+0.0463, +0.1636] | VMC is worse |
| items where both methods answered | 326 | +0.1032 | [+0.0463, +0.1636] | VMC is worse |
| complete case (rule as first registered) | 326 | +0.1032 | [+0.0463, +0.1636] | VMC is worse |
| piecewise tails on both sides | 326 | +0.1031 | [+0.0461, +0.1634] | VMC is worse |
| without suspect labels | 262 | +0.0932 | [+0.0295, +0.1611] | VMC is worse |

Item by item: VMC scored better on 173, direct on 153, ties 0 (sign test p = 0.2926). Median difference -0.0147 [-0.0427, +0.0252].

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
| dq | 0.419 | 0.284 | 0.29 | 0.63 | 0.99 | 8.42e-37 | 0.818 | 0 |
| dq+recal | 0.396 | 0.283 | 0.60 | 0.91 | 2.25 | 0.0942 | 0.818 | 0 |
| dq_pw | 0.419 | 0.283 | 0.29 | 0.63 | 0.99 | 8.42e-37 | 0.818 | 0 |
| dq_pw+recal | 0.396 | 0.283 | 0.60 | 0.91 | 2.25 | 0.0942 | 0.818 | 0 |
| dq_ens | 0.418 | 0.282 | 0.29 | 0.65 | 1.13 | 5.25e-32 | 0.816 | 0 |
| dq_ens+recal | 0.399 | 0.282 | 0.59 | 0.92 | 2.35 | 0.355 | 0.816 | 0 |
| vmc | 0.552 | 0.288 | 0.24 | 0.50 | 0.55 | 5.96e-72 | 0.773 | 0 |
| vmc+recal | 0.499 | 0.308 | 0.53 | 0.88 | 1.93 | 0.00555 | 0.770 | 0 |
| vmc_ind | 0.552 | 0.288 | 0.24 | 0.50 | 0.55 | 5.96e-72 | 0.773 | 0 |
| vmc_ind+recal | 0.499 | 0.308 | 0.53 | 0.88 | 1.93 | 0.00555 | 0.770 | 0 |
| vmc_self | 0.531 | 0.274 | 0.30 | 0.61 | 0.69 | 4.47e-42 | 0.773 | 0 |
| vmc_self+recal | 0.499 | 0.310 | 0.54 | 0.90 | 1.91 | 0.00574 | 0.770 | 0 |
| vmc_pw | 0.553 | 0.288 | 0.24 | 0.49 | 0.55 | 7.53e-75 | 0.773 | 0 |
| vmc_pw+recal | 0.499 | 0.309 | 0.53 | 0.88 | 1.93 | 0.00555 | 0.770 | 0 |
| vmc_ens | 0.551 | 0.255 | 0.28 | 0.58 | 0.78 | 8.01e-50 | 0.770 | 0 |
| vmc_ens+recal | 0.503 | 0.287 | 0.56 | 0.87 | 2.07 | 0.122 | 0.770 | 0 |

Direct point estimate: fp_score 0.818, median |log10 error| 0.432.

Recalibrated coverage uses split-conformal (CQR) intervals; recalibrated CRPS uses the affine fit. CRPS is computed from 99 quantiles and reads about 1% high for every method.

## Preregistered contrasts (paired bootstrap, 10,000 resamples)

| contrast | n | mean diff (a - b) | 95% CI | p | p (Holm) | complete case: n, mean diff, 95% CI |
|---|---|---|---|---|---|---|
| H1 primary: VMC vs direct, both recalibrated, CRPS | 326 | +0.1032 | [+0.0463, +0.1636] | 0.0001 | primary | 326, +0.1032, [+0.0463, +0.1636] |
| H2: VMC vs direct, raw, CRPS | 326 | +0.1328 | [+0.0567, +0.2143] | 0.0004 | 0.0024 | 326, +0.1328, [+0.0567, +0.2143] |
| H3: copula vs independence (same elicitation), raw, CRPS | 326 | +0.0000 | [+0.0000, +0.0000] | 1.0000 | 1.0000 | 326, +0.0000, [+0.0000, +0.0000] |
| H4: VMC ensemble vs VMC single, recalibrated, CRPS | 326 | +0.0041 | [-0.0020, +0.0103] | 0.1908 | 0.5724 | 326, +0.0041, [-0.0020, +0.0103] |
| H5: VMC ensemble vs direct ensemble, recalibrated, CRPS | 326 | +0.1045 | [+0.0447, +0.1680] | 0.0004 | 0.0024 | 326, +0.1045, [+0.0447, +0.1680] |
| H6: simulation vs model's own combination (same reply), recalibrated, CRPS | 326 | +0.0003 | [-0.0002, +0.0007] | 0.3286 | 0.6572 | 326, +0.0003, [-0.0002, +0.0007] |
| S1: VMC vs direct, raw, 90% coverage | 326 | -0.1288 | [-0.2025, -0.0552] | 0.0008 | 0.0032 | 326, -0.1288, [-0.2025, -0.0552] |
| S2: metalog vs piecewise tails (VMC), raw, CRPS | 326 | -0.0009 | [-0.0010, -0.0007] | 0.0001 | 0.0007 | 326, -0.0009, [-0.0010, -0.0007] |

Negative CRPS differences favor method a. For coverage, closer to 0.90 is better, so read S1 with the table. Intervals reflect the test items only; the recalibration fit is held fixed.

## Recalibration fitted on the calibration split

- dq: shift +0.05, scale x2.28, CQR90 pad 0.63, CQR50 pad 0.29, fitted on 110 items
- dq_pw: shift +0.05, scale x2.28, CQR90 pad 0.63, CQR50 pad 0.29, fitted on 110 items
- dq_ens: shift +0.05, scale x2.08, CQR90 pad 0.61, CQR50 pad 0.28, fitted on 110 items
- vmc: shift -0.10, scale x2.51, CQR90 pad 0.69, CQR50 pad 0.26, fitted on 110 items
- vmc_ind: shift -0.10, scale x2.51, CQR90 pad 0.69, CQR50 pad 0.26, fitted on 110 items
- vmc_self: shift -0.10, scale x1.96, CQR90 pad 0.61, CQR50 pad 0.23, fitted on 110 items
- vmc_pw: shift -0.10, scale x2.51, CQR90 pad 0.69, CQR50 pad 0.26, fitted on 110 items
- vmc_ens: shift -0.05, scale x2.21, CQR90 pad 0.64, CQR50 pad 0.24, fitted on 110 items

## Exploratory: VMC minus direct (recalibrated CRPS) by decomposition depth of the annotated program

- 2 facts (n=231): +0.0965 [+0.0366, +0.1591]
- 3 facts (n=68): +0.1735 [+0.0086, +0.3593]
- 4+ facts (n=27): -0.0157 [-0.1024, +0.0691]

## Contamination probe

Share of direct point estimates within 1.2% of the stated label: 0.9%. Among labels with three or more significant digits (n=170), where a chance match is unlikely: 1.2%. Among rounder labels (n=156): 0.6%. A high share on the non-round labels suggests the model has seen the dataset. Recalled answers would help the direct methods more than VMC.

## PIT histograms (10 bins, raw)

- dq: [79, 28, 19, 18, 17, 8, 31, 20, 22, 84]
- dq_pw: [79, 28, 20, 17, 17, 8, 31, 20, 23, 83]
- dq_ens: [74, 27, 22, 19, 15, 19, 22, 26, 22, 80]
- vmc: [101, 15, 19, 12, 20, 13, 14, 18, 20, 94]
- vmc_ind: [101, 15, 19, 12, 20, 13, 14, 18, 20, 94]
- vmc_self: [84, 24, 18, 17, 24, 15, 23, 15, 22, 84]
- vmc_pw: [101, 15, 19, 12, 20, 13, 14, 18, 18, 96]
- vmc_ens: [87, 22, 18, 21, 15, 15, 24, 19, 25, 80]
