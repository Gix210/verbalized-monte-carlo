Expected: H1 null (CI covers 0). Raw cov90 well below 0.90 for both; recalibrated near 0.90. H3 = 0 exactly (no claimed correlation).

# VMC evaluation report

Backend `sim:A_null`, prompt version `synthetic`, ensemble k=5.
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
| vmc | 0.363 | 0.262 | 0.20 | 0.52 | 0.79 | 1.33e-61 | 0.847 |
| vmc+recal | 0.328 | 0.233 | 0.56 | 0.94 | 2.18 | 0.221 | 0.846 |
| vmc_ind | 0.363 | 0.262 | 0.20 | 0.52 | 0.79 | 1.33e-61 | 0.847 |
| vmc_ind+recal | 0.328 | 0.233 | 0.56 | 0.94 | 2.18 | 0.221 | 0.846 |
| vmc_self | 0.350 | 0.245 | 0.26 | 0.63 | 0.99 | 8.02e-33 | 0.847 |
| vmc_self+recal | 0.329 | 0.234 | 0.56 | 0.94 | 2.18 | 0.221 | 0.846 |
| vmc_pw | 0.364 | 0.263 | 0.20 | 0.51 | 0.78 | 2.33e-64 | 0.847 |
| vmc_pw+recal | 0.328 | 0.233 | 0.56 | 0.94 | 2.18 | 0.221 | 0.846 |
| vmc_ens | 0.355 | 0.256 | 0.31 | 0.63 | 1.06 | 3.5e-35 | 0.844 |
| vmc_ens+recal | 0.342 | 0.250 | 0.51 | 0.94 | 2.16 | 0.0993 | 0.841 |

Direct point estimate: fp_score 0.839, median |log10 error| 0.407.

Recalibrated coverage uses split-conformal (CQR) intervals; recalibrated CRPS uses the affine fit.

## Preregistered contrasts (paired bootstrap, 10,000 resamples)

| contrast | mean diff (a - b) | 95% CI | p | p (Holm) |
|---|---|---|---|---|
| H1 primary: VMC vs direct, both recalibrated, CRPS | -0.0175 | [-0.0546, +0.0199] | 0.3670 | nan |
| H2: VMC vs direct, raw, CRPS | -0.0083 | [-0.0566, +0.0409] | 0.7508 | 1.0000 |
| H3: copula vs independence (same elicitation), raw, CRPS | +0.0000 | [+0.0000, +0.0000] | 2.0000 | 1.0000 |
| H4: VMC ensemble vs VMC single, recalibrated, CRPS | +0.0139 | [+0.0056, +0.0222] | 0.0012 | 0.0072 |
| H5: VMC ensemble vs direct ensemble, recalibrated, CRPS | -0.0107 | [-0.0509, +0.0298] | 0.6172 | 1.0000 |
| H6: simulation vs model's own combination (same reply), recalibrated, CRPS | -0.0002 | [-0.0004, +0.0000] | 0.0558 | 0.2232 |
| S1: VMC vs direct, raw, 90% coverage | -0.0967 | [-0.1733, -0.0233] | 0.0130 | 0.0650 |
| S2: metalog vs piecewise tails (VMC), raw, CRPS | -0.0005 | [-0.0006, -0.0005] | 0.0001 | 0.0007 |

Negative CRPS differences favor method a. For coverage, closer to 0.90 is better, so read S1 with the table.

## Recalibration fitted on the calibration split

- dq: shift +0.05, scale x1.96, CQR90 pad 0.47, CQR50 pad 0.21
- dq_pw: shift +0.05, scale x1.96, CQR90 pad 0.47, CQR50 pad 0.21
- dq_ens: shift +0.05, scale x1.78, CQR90 pad 0.43, CQR50 pad 0.20
- vmc: shift -0.05, scale x2.67, CQR90 pad 0.69, CQR50 pad 0.27
- vmc_ind: shift -0.05, scale x2.67, CQR90 pad 0.69, CQR50 pad 0.27
- vmc_self: shift -0.05, scale x2.15, CQR90 pad 0.60, CQR50 pad 0.23
- vmc_pw: shift -0.05, scale x2.67, CQR90 pad 0.70, CQR50 pad 0.27
- vmc_ens: shift -0.10, scale x1.90, CQR90 pad 0.55, CQR50 pad 0.19

## Exploratory: VMC minus direct (recalibrated CRPS) by decomposition depth of the annotated program

- 2 facts (n=214): -0.0234 [-0.0680, +0.0205]
- 3 facts (n=64): +0.0374 [-0.0478, +0.1234]
- 4+ facts (n=22): -0.1200 [-0.2457, -0.0103]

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
- vmc_ens: [79, 19, 17, 15, 14, 20, 25, 19, 28, 64]
