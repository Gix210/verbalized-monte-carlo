Expected: H1 negative (VMC better) with CI excluding 0.

# VMC evaluation report

Backend `sim:B_vmc_more_accurate`, prompt version `synthetic`, ensemble k=5.
Complete-case items: {'calibration': 150, 'test': 300, 'all_rows': 450}. Scores are on log10 of the answer; lower CRPS is better.

## Failure rates (share of items where the method produced no valid forecast)

- point: 0.0%
- dq: 0.0%
- dq_pw: 0.0%
- dq_ens: 0.0%
- vmc: 0.0%
- vmc_ind: 0.0%
- vmc_self: 0.0%
- vmc_pw: 0.0%
- vmc_ens: 0.0%

## Scores on the evaluation split

| method | CRPS mean | CRPS median | cov50 | cov90 | median 90% width | Cooke cal. | fp_score |
|---|---|---|---|---|---|---|---|
| dq | 0.372 | 0.265 | 0.24 | 0.61 | 0.99 | 3.12e-37 | 0.839 |
| dq+recal | 0.346 | 0.253 | 0.50 | 0.91 | 1.94 | 0.637 | 0.838 |
| dq_pw | 0.372 | 0.265 | 0.24 | 0.61 | 0.99 | 3.12e-37 | 0.839 |
| dq_pw+recal | 0.346 | 0.253 | 0.50 | 0.91 | 1.94 | 0.637 | 0.838 |
| dq_ens | 0.373 | 0.263 | 0.25 | 0.65 | 1.07 | 4.83e-30 | 0.836 |
| dq_ens+recal | 0.353 | 0.248 | 0.52 | 0.90 | 1.92 | 0.434 | 0.836 |
| vmc | 0.254 | 0.184 | 0.20 | 0.52 | 0.55 | 1.33e-61 | 0.893 |
| vmc+recal | 0.231 | 0.165 | 0.56 | 0.94 | 1.52 | 0.132 | 0.892 |
| vmc_ind | 0.254 | 0.184 | 0.20 | 0.52 | 0.55 | 1.33e-61 | 0.893 |
| vmc_ind+recal | 0.231 | 0.165 | 0.56 | 0.94 | 1.52 | 0.132 | 0.892 |
| vmc_self | 0.245 | 0.172 | 0.26 | 0.63 | 0.69 | 8.02e-33 | 0.893 |
| vmc_self+recal | 0.231 | 0.165 | 0.56 | 0.94 | 1.52 | 0.0934 | 0.892 |
| vmc_pw | 0.255 | 0.184 | 0.20 | 0.51 | 0.55 | 2.33e-64 | 0.893 |
| vmc_pw+recal | 0.231 | 0.164 | 0.56 | 0.94 | 1.52 | 0.184 | 0.892 |
| vmc_ens | 0.249 | 0.175 | 0.38 | 0.69 | 0.89 | 1.11e-21 | 0.888 |
| vmc_ens+recal | 0.246 | 0.180 | 0.51 | 0.93 | 1.57 | 0.133 | 0.887 |

Direct point estimate: fp_score 0.839, median |log10 error| 0.407.

Recalibrated coverage uses split-conformal (CQR) intervals; recalibrated CRPS uses the affine fit.

## Preregistered contrasts (paired bootstrap, 10,000 resamples)

| contrast | mean diff (a - b) | 95% CI | p | p (Holm) |
|---|---|---|---|---|
| H1 primary: VMC vs direct, both recalibrated, CRPS | -0.1153 | [-0.1485, -0.0823] | 0.0001 | nan |
| H2: VMC vs direct, raw, CRPS | -0.1173 | [-0.1596, -0.0749] | 0.0001 | 0.0007 |
| H3: copula vs independence (same elicitation), raw, CRPS | +0.0000 | [+0.0000, +0.0000] | 2.0000 | 1.0000 |
| H4: VMC ensemble vs VMC single, recalibrated, CRPS | +0.0150 | [+0.0072, +0.0229] | 0.0002 | 0.0008 |
| H5: VMC ensemble vs direct ensemble, recalibrated, CRPS | -0.1074 | [-0.1433, -0.0716] | 0.0001 | 0.0007 |
| H6: simulation vs model's own combination (same reply), recalibrated, CRPS | -0.0001 | [-0.0002, +0.0000] | 0.0994 | 0.1988 |
| S1: VMC vs direct, raw, 90% coverage | -0.0967 | [-0.1733, -0.0233] | 0.0130 | 0.0390 |
| S2: metalog vs piecewise tails (VMC), raw, CRPS | -0.0004 | [-0.0004, -0.0003] | 0.0001 | 0.0007 |

Negative CRPS differences favor method a. For coverage, closer to 0.90 is better, so read S1 with the table.

## Recalibration fitted on the calibration split

- dq: shift +0.05, scale x1.96, CQR90 pad 0.47, CQR50 pad 0.21
- dq_pw: shift +0.05, scale x1.96, CQR90 pad 0.47, CQR50 pad 0.21
- dq_ens: shift +0.05, scale x1.78, CQR90 pad 0.43, CQR50 pad 0.20
- vmc: shift -0.05, scale x2.67, CQR90 pad 0.49, CQR50 pad 0.19
- vmc_ind: shift -0.05, scale x2.67, CQR90 pad 0.49, CQR50 pad 0.19
- vmc_self: shift -0.05, scale x2.15, CQR90 pad 0.42, CQR50 pad 0.16
- vmc_pw: shift -0.05, scale x2.67, CQR90 pad 0.49, CQR50 pad 0.19
- vmc_ens: shift -0.05, scale x1.53, CQR90 pad 0.34, CQR50 pad 0.09

## Exploratory: VMC minus direct (recalibrated CRPS) by decomposition depth of the annotated program

- 2 facts (n=214): -0.1209 [-0.1613, -0.0822]
- 3 facts (n=64): -0.0673 [-0.1407, +0.0022]
- 4+ facts (n=22): -0.2008 [-0.3237, -0.0933]

## Contamination probe

Share of direct point estimates within 1.2% of the stated label: 0.7%. Fermi answers are rough, so a high share suggests the model has seen the dataset.

## PIT histograms (10 bins, raw)

- dq: [82, 26, 16, 17, 12, 10, 22, 18, 18, 79]
- dq_pw: [82, 26, 17, 16, 12, 10, 22, 18, 19, 78]
- dq_ens: [73, 33, 16, 19, 12, 19, 14, 21, 19, 74]
- vmc: [100, 11, 17, 11, 9, 12, 12, 16, 28, 84]
- vmc_ind: [100, 11, 17, 11, 9, 12, 12, 16, 28, 84]
- vmc_self: [78, 24, 20, 15, 11, 14, 19, 19, 27, 73]
- vmc_pw: [100, 11, 17, 11, 9, 12, 12, 16, 26, 86]
- vmc_ens: [63, 22, 21, 22, 17, 26, 28, 25, 24, 52]
