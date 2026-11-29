# VMC evaluation report

Backend `anthropic:claude-sonnet-5-5`, prompt version `2026-11-28.2`, ensemble k=5.
Items: 110 calibration, 326 test. Scores are on log10 of the answer; lower CRPS is better.

## Primary result (H1)

**no difference detected between VMC and direct elicitation** after recalibrating both: mean CRPS difference (VMC minus direct) +0.0861, 95% CI [-0.0049, +0.1875], n=326. Negative favors VMC. The rule fixed in advance: VMC "works" only if this whole interval is below 0.

Every other reading below gives the same verdict.

| reading of H1 | n | mean diff | 95% CI | verdict |
|---|---|---|---|---|
| all items (primary) | 326 | +0.0861 | [-0.0049, +0.1875] | no difference detected |
| items where both methods answered | 317 | +0.0308 | [-0.0408, +0.0909] | no difference detected |
| complete case (rule as first registered) | 316 | +0.0304 | [-0.0413, +0.0911] | no difference detected |
| piecewise tails on both sides | 326 | +0.0869 | [-0.0040, +0.1880] | no difference detected |
| without suspect labels | 262 | +0.0753 | [-0.0301, +0.1975] | no difference detected |

Item by item: VMC scored better on 136, direct on 190, ties 0 (sign test p = 0.0033). Median difference +0.0071 [+0.0021, +0.0131].

## Failure rates (share of items where the method produced no valid forecast)

A failed forecast is scored with the fallback (the spread of the calibration answers, 90% width 23.5 orders of magnitude).

| method | all items | calibration | test | needed a second attempt | values repaired |
|---|---|---|---|---|---|
| point | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| dq | 0.2% | 0.0% | 0.3% | 0.5% | 12.0% |
| dq_pw | 0.2% | 0.0% | 0.3% | 0.5% | 12.0% |
| dq_ens | 0.2% | 0.0% | 0.3% | 0.0% | 0.0% |
| vmc | 3.0% | 4.5% | 2.5% | 5.7% | 35.2% |
| vmc_ind | 3.0% | 4.5% | 2.5% | 5.7% | 0.0% |
| vmc_self | 3.2% | 4.5% | 2.8% | 5.7% | 0.0% |
| vmc_pw | 3.0% | 4.5% | 2.5% | 5.7% | 0.0% |
| vmc_ens | 1.1% | 1.8% | 0.9% | 0.0% | 0.0% |

VMC simulations: 0.10% of draws dropped on average (not finite or not positive); 0.2% of items lost more than 1% of draws; 25.8% of decompositions stated at least one correlation; correlation matrix repaired in 0.0%; warnings in 0.2%.
dq_ens: 4.99 valid members per item on average (of 5).
vmc_ens: 4.86 valid members per item on average (of 5).

## Scores on the test split, all items

| method | CRPS mean | CRPS median | cov50 | cov90 | median 90% width | Cooke cal. | fp_score | fallback used |
|---|---|---|---|---|---|---|---|---|
| dq | 0.489 | 0.234 | 0.28 | 0.61 | 1.05 | 1.99e-41 | 0.817 | 1 |
| dq+recal | 0.471 | 0.286 | 0.49 | 0.96 | 2.65 | 0.0101 | 0.817 | 1 |
| dq_pw | 0.488 | 0.235 | 0.28 | 0.61 | 1.05 | 1.99e-41 | 0.817 | 1 |
| dq_pw+recal | 0.470 | 0.288 | 0.49 | 0.96 | 2.65 | 0.0101 | 0.817 | 1 |
| dq_ens | 0.483 | 0.230 | 0.29 | 0.62 | 1.07 | 4.73e-39 | 0.819 | 1 |
| dq_ens+recal | 0.475 | 0.296 | 0.51 | 0.97 | 2.61 | 0.125 | 0.819 | 1 |
| vmc | 0.601 | 0.252 | 0.25 | 0.49 | 0.70 | 2.4e-74 | 0.802 | 8 |
| vmc+recal | 0.557 | 0.312 | 0.51 | 0.94 | 2.84 | 9.56e-08 | 0.802 | 8 |
| vmc_ind | 0.601 | 0.249 | 0.25 | 0.49 | 0.71 | 2.4e-74 | 0.802 | 8 |
| vmc_ind+recal | 0.557 | 0.309 | 0.52 | 0.94 | 2.93 | 3.13e-08 | 0.802 | 8 |
| vmc_self | 0.611 | 0.254 | 0.26 | 0.50 | 0.70 | 6.74e-72 | 0.802 | 9 |
| vmc_self+recal | 0.567 | 0.308 | 0.51 | 0.95 | 3.31 | 9.03e-08 | 0.802 | 9 |
| vmc_pw | 0.602 | 0.252 | 0.25 | 0.49 | 0.70 | 2.4e-74 | 0.802 | 8 |
| vmc_pw+recal | 0.557 | 0.311 | 0.51 | 0.94 | 2.86 | 9.56e-08 | 0.802 | 8 |
| vmc_ens | 0.525 | 0.222 | 0.25 | 0.51 | 0.77 | 2.92e-70 | 0.814 | 3 |
| vmc_ens+recal | 0.505 | 0.308 | 0.53 | 0.93 | 2.51 | 5.17e-10 | 0.813 | 3 |

Direct point estimate: fp_score 0.828, median |log10 error| 0.328.

Recalibrated coverage uses split-conformal (CQR) intervals; recalibrated CRPS uses the affine fit. CRPS is computed from 99 quantiles and reads about 1% high for every method.

## Preregistered contrasts (paired bootstrap, 10,000 resamples)

| contrast | n | mean diff (a - b) | 95% CI | p | p (Holm) | complete case: n, mean diff, 95% CI |
|---|---|---|---|---|---|---|
| H1 primary: VMC vs direct, both recalibrated, CRPS | 326 | +0.0861 | [-0.0049, +0.1875] | 0.0638 | primary | 316, +0.0304, [-0.0413, +0.0911] |
| H2: VMC vs direct, raw, CRPS | 326 | +0.1126 | [+0.0170, +0.2174] | 0.0232 | 0.1392 | 316, +0.0578, [-0.0212, +0.1250] |
| H3: copula vs independence (same elicitation), raw, CRPS | 326 | +0.0001 | [-0.0006, +0.0008] | 0.6808 | 0.8232 | 316, +0.0001, [-0.0006, +0.0008] |
| H4: VMC ensemble vs VMC single, recalibrated, CRPS | 326 | -0.0520 | [-0.1368, +0.0019] | 0.0698 | 0.2792 | 316, +0.0016, [-0.0185, +0.0208] |
| H5: VMC ensemble vs direct ensemble, recalibrated, CRPS | 326 | +0.0296 | [-0.0464, +0.0981] | 0.4116 | 0.8232 | 316, +0.0258, [-0.0501, +0.0934] |
| H6: simulation vs model's own combination (same reply), recalibrated, CRPS | 326 | -0.0099 | [-0.0302, +0.0052] | 0.2744 | 0.8232 | 316, -0.0027, [-0.0157, +0.0075] |
| S1: VMC vs direct, raw, 90% coverage | 326 | -0.1196 | [-0.1687, -0.0706] | 0.0001 | 0.0007 | 316, -0.1329, [-0.1804, -0.0854] |
| S2: metalog vs piecewise tails (VMC), raw, CRPS | 326 | -0.0003 | [-0.0006, -0.0000] | 0.0252 | 0.1392 | 316, -0.0003, [-0.0006, -0.0000] |

Negative CRPS differences favor method a. For coverage, closer to 0.90 is better, so read S1 with the table. Intervals reflect the test items only; the recalibration fit is held fixed.

## Recalibration fitted on the calibration split

- dq: shift +0.00, scale x2.08, CQR90 pad 0.80, CQR50 pad 0.10, fitted on 110 items
- dq_pw: shift +0.00, scale x2.08, CQR90 pad 0.80, CQR50 pad 0.10, fitted on 110 items
- dq_ens: shift +0.00, scale x2.15, CQR90 pad 0.77, CQR50 pad 0.10, fitted on 110 items
- vmc: shift +0.00, scale x2.84, CQR90 pad 1.07, CQR50 pad 0.17, fitted on 105 items
- vmc_ind: shift +0.00, scale x2.75, CQR90 pad 1.11, CQR50 pad 0.17, fitted on 105 items
- vmc_self: shift +0.00, scale x2.84, CQR90 pad 1.31, CQR50 pad 0.17, fitted on 105 items
- vmc_pw: shift +0.00, scale x2.84, CQR90 pad 1.08, CQR50 pad 0.16, fitted on 105 items
- vmc_ens: shift -0.05, scale x2.59, CQR90 pad 0.87, CQR50 pad 0.18, fitted on 108 items

## Exploratory: VMC minus direct (recalibrated CRPS) by decomposition depth of the annotated program

- 2 facts (n=231): +0.1015 [+0.0050, +0.2265]
- 3 facts (n=68): +0.0565 [-0.2261, +0.2474]
- 4+ facts (n=27): +0.0295 [-0.0356, +0.1138]

## Contamination probe

Share of direct point estimates within 1.2% of the stated label: 6.4%. Among labels with three or more significant digits (n=170), where a chance match is unlikely: 7.1%. Among rounder labels (n=156): 5.8%. A high share on the non-round labels suggests the model has seen the dataset. Recalled answers would help the direct methods more than VMC.

## PIT histograms (10 bins, raw)

- dq: [68, 20, 29, 17, 11, 22, 16, 30, 21, 92]
- dq_pw: [66, 22, 28, 17, 12, 21, 17, 30, 19, 94]
- dq_ens: [67, 14, 29, 20, 15, 27, 14, 28, 22, 90]
- vmc: [88, 20, 24, 20, 14, 16, 17, 12, 14, 101]
- vmc_ind: [88, 20, 21, 22, 15, 16, 17, 13, 15, 99]
- vmc_self: [89, 18, 24, 19, 14, 19, 14, 18, 14, 97]
- vmc_pw: [87, 20, 25, 20, 14, 14, 19, 12, 15, 100]
- vmc_ens: [82, 23, 25, 21, 13, 17, 11, 22, 12, 100]

## Run record

Served model ids: {'claude-sonnet-5-5': 5829}. Usage: {'calls': 5829, 'input_tokens': 2681703, 'output_tokens': 3057102, 'stop_reasons': {'end_turn': 5829}}. Request settings: `max_tokens=16000;thinking=api-default;effort=api-default`. Code commit `a33ce00e64361eb57647861f109fdcc0eb03370b`.
