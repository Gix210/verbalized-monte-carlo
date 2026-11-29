Expected: H2 (raw) negative: VMC better before recalibration only because it is less overconfident. H1 (recalibrated) near 0. H6 recalibrated near 0 (same medians, only spread differs).

# VMC evaluation report

Backend `sim:C_tunnel_only`, prompt version `synthetic`, ensemble k=5.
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
| dq | 0.395 | 0.296 | 0.17 | 0.42 | 0.69 | 9.92e-91 | 0.839 |
| dq+recal | 0.346 | 0.252 | 0.50 | 0.91 | 1.94 | 0.643 | 0.838 |
| dq_pw | 0.395 | 0.296 | 0.17 | 0.42 | 0.69 | 9.92e-91 | 0.839 |
| dq_pw+recal | 0.346 | 0.253 | 0.50 | 0.91 | 1.94 | 0.643 | 0.838 |
| dq_ens | 0.391 | 0.290 | 0.21 | 0.50 | 0.80 | 3.47e-66 | 0.836 |
| dq_ens+recal | 0.354 | 0.249 | 0.52 | 0.90 | 1.94 | 0.371 | 0.836 |
| vmc | 0.337 | 0.233 | 0.33 | 0.74 | 1.26 | 1.3e-13 | 0.847 |
| vmc+recal | 0.329 | 0.234 | 0.56 | 0.94 | 2.18 | 0.244 | 0.846 |
| vmc_ind | 0.337 | 0.233 | 0.33 | 0.74 | 1.26 | 1.3e-13 | 0.847 |
| vmc_ind+recal | 0.329 | 0.234 | 0.56 | 0.94 | 2.18 | 0.244 | 0.846 |
| vmc_self | 0.371 | 0.273 | 0.17 | 0.45 | 0.69 | 9.61e-82 | 0.847 |
| vmc_self+recal | 0.328 | 0.233 | 0.56 | 0.94 | 2.18 | 0.221 | 0.846 |
| vmc_pw | 0.337 | 0.233 | 0.33 | 0.73 | 1.25 | 1.6e-14 | 0.847 |
| vmc_pw+recal | 0.328 | 0.233 | 0.56 | 0.94 | 2.18 | 0.244 | 0.846 |
| vmc_ens | 0.341 | 0.248 | 0.40 | 0.79 | 1.44 | 1.17e-07 | 0.844 |
| vmc_ens+recal | 0.340 | 0.249 | 0.52 | 0.94 | 2.14 | 0.0917 | 0.841 |

Direct point estimate: fp_score 0.839, median |log10 error| 0.407.

Recalibrated coverage uses split-conformal (CQR) intervals; recalibrated CRPS uses the affine fit.

## Preregistered contrasts (paired bootstrap, 10,000 resamples)

| contrast | mean diff (a - b) | 95% CI | p | p (Holm) |
|---|---|---|---|---|
| H1 primary: VMC vs direct, both recalibrated, CRPS | -0.0175 | [-0.0546, +0.0201] | 0.3688 | nan |
| H2: VMC vs direct, raw, CRPS | -0.0578 | [-0.1056, -0.0093] | 0.0190 | 0.0570 |
| H3: copula vs independence (same elicitation), raw, CRPS | +0.0000 | [+0.0000, +0.0000] | 2.0000 | 1.0000 |
| H4: VMC ensemble vs VMC single, recalibrated, CRPS | +0.0118 | [+0.0040, +0.0197] | 0.0042 | 0.0210 |
| H5: VMC ensemble vs direct ensemble, recalibrated, CRPS | -0.0139 | [-0.0541, +0.0264] | 0.5060 | 1.0000 |
| H6: simulation vs model's own combination (same reply), recalibrated, CRPS | +0.0002 | [+0.0001, +0.0004] | 0.0044 | 0.0210 |
| S1: VMC vs direct, raw, 90% coverage | +0.3200 | [+0.2467, +0.3900] | 0.0001 | 0.0007 |
| S2: metalog vs piecewise tails (VMC), raw, CRPS | -0.0004 | [-0.0005, -0.0003] | 0.0001 | 0.0007 |

Negative CRPS differences favor method a. For coverage, closer to 0.90 is better, so read S1 with the table.

## Recalibration fitted on the calibration split

- dq: shift +0.05, scale x2.75, CQR90 pad 0.62, CQR50 pad 0.27
- dq_pw: shift +0.05, scale x2.75, CQR90 pad 0.62, CQR50 pad 0.27
- dq_ens: shift +0.05, scale x2.36, CQR90 pad 0.57, CQR50 pad 0.26
- vmc: shift -0.05, scale x1.68, CQR90 pad 0.46, CQR50 pad 0.17
- vmc_ind: shift -0.05, scale x1.68, CQR90 pad 0.46, CQR50 pad 0.17
- vmc_self: shift -0.05, scale x3.02, CQR90 pad 0.74, CQR50 pad 0.29
- vmc_pw: shift -0.05, scale x1.68, CQR90 pad 0.47, CQR50 pad 0.17
- vmc_ens: shift -0.10, scale x1.43, CQR90 pad 0.35, CQR50 pad 0.13

## Exploratory: VMC minus direct (recalibrated CRPS) by decomposition depth of the annotated program

- 2 facts (n=214): -0.0235 [-0.0681, +0.0206]
- 3 facts (n=64): +0.0376 [-0.0478, +0.1236]
- 4+ facts (n=22): -0.1203 [-0.2468, -0.0096]

## Contamination probe

Share of direct point estimates within 1.2% of the stated label: 0.7%. Fermi answers are rough, so a high share suggests the model has seen the dataset.

## PIT histograms (10 bins, raw)

- dq: [105, 16, 13, 11, 8, 9, 11, 12, 21, 94]
- dq_pw: [105, 16, 13, 11, 8, 9, 11, 12, 21, 94]
- dq_ens: [97, 23, 8, 14, 11, 13, 13, 12, 24, 85]
- vmc: [55, 40, 16, 20, 17, 16, 24, 31, 26, 55]
- vmc_ind: [55, 40, 16, 20, 17, 16, 24, 31, 26, 55]
- vmc_self: [102, 16, 11, 11, 8, 11, 12, 13, 22, 94]
- vmc_pw: [56, 39, 16, 20, 17, 16, 24, 30, 26, 56]
- vmc_ens: [48, 36, 23, 20, 16, 30, 28, 28, 27, 44]
