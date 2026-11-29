Expected: S1 positive: VMC's raw 90% coverage is far above direct's, only because it states a wider spread. H2 (raw CRPS) leans negative for the same reason. H1 (recalibrated) near 0: the advantage is gone once both are recalibrated. H6 near 0 (same medians, only spread differs).

# VMC evaluation report

Backend `sim:C_tunnel_only`, prompt version `synthetic`, ensemble k=5.
Items: 110 calibration, 326 test. Scores are on log10 of the answer; lower CRPS is better.

## Primary result (H1)

**no difference detected between VMC and direct elicitation** after recalibrating both: mean CRPS difference (VMC minus direct) -0.0028, 95% CI [-0.0375, +0.0328], n=326. Negative favors VMC. The rule fixed in advance: VMC "works" only if this whole interval is below 0.

Every other reading below gives the same verdict.

| reading of H1 | n | mean diff | 95% CI | verdict |
|---|---|---|---|---|
| all items (primary) | 326 | -0.0028 | [-0.0375, +0.0328] | no difference detected |
| items where both methods answered | 326 | -0.0028 | [-0.0375, +0.0328] | no difference detected |
| complete case (rule as first registered) | 326 | -0.0028 | [-0.0375, +0.0328] | no difference detected |
| piecewise tails on both sides | 326 | -0.0029 | [-0.0376, +0.0328] | no difference detected |
| without suspect labels | 262 | +0.0003 | [-0.0403, +0.0409] | no difference detected |

Item by item: VMC scored better on 175, direct on 151, ties 0 (sign test p = 0.2026). Median difference -0.0152 [-0.0286, +0.0045].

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
| dq | 0.372 | 0.272 | 0.20 | 0.45 | 0.69 | 9.07e-87 | 0.847 | 0 |
| dq+recal | 0.332 | 0.247 | 0.59 | 0.92 | 2.19 | 0.114 | 0.847 | 0 |
| dq_pw | 0.372 | 0.272 | 0.20 | 0.45 | 0.69 | 9.07e-87 | 0.847 | 0 |
| dq_pw+recal | 0.332 | 0.247 | 0.59 | 0.92 | 2.19 | 0.114 | 0.847 | 0 |
| dq_ens | 0.366 | 0.260 | 0.22 | 0.54 | 0.82 | 4.87e-61 | 0.846 | 0 |
| dq_ens+recal | 0.337 | 0.248 | 0.60 | 0.92 | 2.20 | 0.59 | 0.846 | 0 |
| vmc | 0.333 | 0.241 | 0.35 | 0.77 | 1.26 | 9.65e-10 | 0.850 | 0 |
| vmc+recal | 0.329 | 0.236 | 0.52 | 0.91 | 1.91 | 0.00825 | 0.848 | 0 |
| vmc_ind | 0.333 | 0.241 | 0.35 | 0.77 | 1.26 | 9.65e-10 | 0.850 | 0 |
| vmc_ind+recal | 0.329 | 0.236 | 0.52 | 0.91 | 1.91 | 0.00825 | 0.848 | 0 |
| vmc_self | 0.366 | 0.283 | 0.22 | 0.45 | 0.69 | 5.85e-89 | 0.850 | 0 |
| vmc_self+recal | 0.329 | 0.235 | 0.52 | 0.91 | 1.91 | 0.00649 | 0.848 | 0 |
| vmc_pw | 0.333 | 0.241 | 0.35 | 0.76 | 1.25 | 5.6e-12 | 0.850 | 0 |
| vmc_pw+recal | 0.329 | 0.235 | 0.52 | 0.91 | 1.91 | 0.00825 | 0.848 | 0 |
| vmc_ens | 0.337 | 0.238 | 0.38 | 0.78 | 1.33 | 2.03e-09 | 0.848 | 0 |
| vmc_ens+recal | 0.335 | 0.234 | 0.54 | 0.90 | 1.91 | 0.0075 | 0.846 | 0 |

Direct point estimate: fp_score 0.847, median |log10 error| 0.382.

Recalibrated coverage uses split-conformal (CQR) intervals; recalibrated CRPS uses the affine fit. CRPS is computed from 99 quantiles and reads about 1% high for every method.

## Preregistered contrasts (paired bootstrap, 10,000 resamples)

| contrast | n | mean diff (a - b) | 95% CI | p | p (Holm) | complete case: n, mean diff, 95% CI |
|---|---|---|---|---|---|---|
| H1 primary: VMC vs direct, both recalibrated, CRPS | 326 | -0.0028 | [-0.0375, +0.0328] | 0.8880 | primary | 326, -0.0028, [-0.0375, +0.0328] |
| H2: VMC vs direct, raw, CRPS | 326 | -0.0392 | [-0.0856, +0.0074] | 0.0958 | 0.2874 | 326, -0.0392, [-0.0856, +0.0074] |
| H3: copula vs independence (same elicitation), raw, CRPS | 326 | +0.0000 | [+0.0000, +0.0000] | 1.0000 | 1.0000 | 326, +0.0000, [+0.0000, +0.0000] |
| H4: VMC ensemble vs VMC single, recalibrated, CRPS | 326 | +0.0058 | [+0.0015, +0.0101] | 0.0064 | 0.0320 | 326, +0.0058, [+0.0015, +0.0101] |
| H5: VMC ensemble vs direct ensemble, recalibrated, CRPS | 326 | -0.0022 | [-0.0378, +0.0340] | 0.9194 | 1.0000 | 326, -0.0022, [-0.0378, +0.0340] |
| H6: simulation vs model's own combination (same reply), recalibrated, CRPS | 326 | +0.0001 | [-0.0000, +0.0003] | 0.0568 | 0.2272 | 326, +0.0001, [-0.0000, +0.0003] |
| S1: VMC vs direct, raw, 90% coverage | 326 | +0.3190 | [+0.2485, +0.3896] | 0.0001 | 0.0007 | 326, +0.3190, [+0.2485, +0.3896] |
| S2: metalog vs piecewise tails (VMC), raw, CRPS | 326 | -0.0004 | [-0.0004, -0.0003] | 0.0001 | 0.0007 | 326, -0.0004, [-0.0004, -0.0003] |

Negative CRPS differences favor method a. For coverage, closer to 0.90 is better, so read S1 with the table. Intervals reflect the test items only; the recalibration fit is held fixed.

## Recalibration fitted on the calibration split

- dq: shift +0.05, scale x3.21, CQR90 pad 0.75, CQR50 pad 0.33, fitted on 110 items
- dq_pw: shift +0.05, scale x3.21, CQR90 pad 0.75, CQR50 pad 0.33, fitted on 110 items
- dq_ens: shift +0.05, scale x2.67, CQR90 pad 0.69, CQR50 pad 0.30, fitted on 110 items
- vmc: shift -0.10, scale x1.57, CQR90 pad 0.32, CQR50 pad 0.17, fitted on 110 items
- vmc_ind: shift -0.10, scale x1.57, CQR90 pad 0.32, CQR50 pad 0.17, fitted on 110 items
- vmc_self: shift -0.10, scale x2.84, CQR90 pad 0.61, CQR50 pad 0.29, fitted on 110 items
- vmc_pw: shift -0.10, scale x1.57, CQR90 pad 0.33, CQR50 pad 0.17, fitted on 110 items
- vmc_ens: shift -0.10, scale x1.48, CQR90 pad 0.29, CQR50 pad 0.16, fitted on 110 items

## Exploratory: VMC minus direct (recalibrated CRPS) by decomposition depth of the annotated program

- 2 facts (n=231): -0.0001 [-0.0409, +0.0409]
- 3 facts (n=68): +0.0052 [-0.0776, +0.0899]
- 4+ facts (n=27): -0.0466 [-0.1354, +0.0434]

## Contamination probe

Share of direct point estimates within 1.2% of the stated label: 0.9%. Among labels with three or more significant digits (n=170), where a chance match is unlikely: 1.2%. Among rounder labels (n=156): 0.6%. A high share on the non-round labels suggests the model has seen the dataset. Recalled answers would help the direct methods more than VMC.

## PIT histograms (10 bins, raw)

- dq: [102, 18, 19, 10, 12, 6, 21, 13, 21, 104]
- dq_pw: [102, 18, 19, 10, 12, 6, 21, 13, 21, 104]
- dq_ens: [91, 26, 13, 14, 11, 20, 13, 19, 27, 92]
- vmc: [62, 36, 18, 24, 27, 20, 25, 25, 23, 66]
- vmc_ind: [62, 36, 18, 24, 27, 20, 25, 25, 23, 66]
- vmc_self: [104, 17, 15, 14, 17, 11, 15, 15, 17, 101]
- vmc_pw: [62, 36, 18, 24, 27, 20, 25, 25, 23, 66]
- vmc_ens: [57, 35, 18, 30, 25, 22, 29, 25, 25, 60]
