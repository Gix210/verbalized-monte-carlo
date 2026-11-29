# Label audit of the Fermi dataset

The eval scores forecasts against the dataset's stated answers. This file records how those answers were checked, what was removed and why. Both stages were finished before any LLM forecast existed, so no decision here could depend on which method does well.

## Stage 1: arithmetic and units (`scripts/audit_fermi.py`)

Every item's annotated program is recomputed with units and compared with its stated answer.

| result | items |
|---|---|
| raw realFP items (185 train, 125 val, 557 test) | 867 |
| consistent: stated answer within 10x of its own program | 859 |
| inconsistent: all about 100x off (percent written as a fraction or the reverse) | 6 |
| non-positive answer | 1 |
| program cannot be compiled (a real unit error) | 1 |
| consistent but single-fact lookups, nothing to decompose | 22 |
| **kept: consistent with at least two facts** | **837** |

Of the 837 kept items, none disagrees with its own program by more than 2x and 15 disagree by more than 10%.

Two details changed during the review of 2026-11-29. The dataset ships unit aliases (`people` = `person`, `gm` = gram) that the first version of the audit did not load, and many dollar answers come from facts written as bare numbers. Both made correct items look like unit errors. Fixing that moved 18 items from "cannot be compiled" to "consistent". Answers with the unit glued to the number (`$52`, `58.5g`, `15%`) now keep their unit, so the model is told to answer "in USD" instead of "as a plain number".

## Repeated questions

The raw files repeat questions: the 837 kept items contain 740 distinct questions, and 76 questions appear both in the official train/val files and in the official test file. A test question that also sits in the calibration split is a leak, even if a small one. Each distinct question is kept once. If it occurs in the test file, the test copy is kept. (`qhash` in `data/fermi_audit.json` is a hash of the question text with case and punctuation removed, so repeats can be found without storing the text.)

## Stage 2: are the stated answers right? (`data/label_audit_stage2.json`)

Stage 1 cannot see a wrong fact. The first test item divides the volume of the oceans by a golf ball volume given as 4e-5 km³ (the real value is about 4e-14 km³), so its stated answer is wrong by nine orders of magnitude and still passes stage 1.

A spot check of 20 random stage-1 items (seed 20261129, drawn before reading them) found 7 unusable: five stated answers wrong by more than 1,000x, one question that cannot be answered, and one whose text is only a name. That is 35% (95% interval 15% to 59%), so all 740 distinct questions were then read.

**Who and how.** The reviewer was an LLM (the independent reviewer asked to check this repository), reading each question with its annotated facts, program and stated answer, and working out the quantity from general knowledge. No web lookup was used. No forecast from the evaluated model existed.

**Flags.**

| flag | meaning | questions | in the eval? |
|---|---|---|---|
| `ok` | stated answer within about 10x of a careful estimate | 345 | yes |
| `suspect` | may be off by 10x or more, but it depends on assumptions the question leaves open, or the reviewer was not sure | 91 | yes, marked; a sensitivity analysis leaves them out |
| `bad_label` | stated answer wrong by 10x or more for a reason that can be named: a wrong fact, a unit slip, or a program that computes something other than what is asked | 185 | no |
| `ill_posed` | no answer can be right: broken text, a reference to something not in the question, an undefined quantity, or invented inputs with no real-world counterpart | 119 | no |

Each flagged row carries a one-line reason in the reviewer's words.

**Result.** 304 of 740 questions (41%) are removed. The eval uses the remaining 436: 110 calibration and 326 test (`data/frozen_items.json`, built by `scripts/freeze_items.py`). All of them are used; nothing is sampled.

Examples of what was removed, in paraphrase: a gold nucleus density of 3,806 g/cm³ (real: about 2×10¹⁴); the Earth's atmosphere at 6×10¹⁰ kg (real: 5×10¹⁸); the time for one bacterium doubling every six minutes to reach the Earth's volume given as 5×10³⁵ hours (real: about 13 hours); the number of humans who ever lived at 8×10¹⁴ (real: about 10¹¹).

## Why remove them instead of scoring robustly

A simulation with the harness's own functions (`scripts/synthetic_study.py`, `power` with `bad_share`) shows what a 30% share of grossly wrong answers does. The mean score becomes about 7 times larger (0.34 to 2.34) and is dominated by the wrong answers, the fitted recalibration widens forecasts by x5.4 instead of x2.0 to cover them, and the chance of detecting a real 20% accuracy gain falls from 96-100% to between 19% and 42%, depending on how strongly the two methods' errors go together. Coverage figures stop meaning anything: a forecast cannot be called overconfident for missing an answer that is itself wrong.

## Limits

- One reviewer read all 740 questions, working from memory. A second, independent rater (another LLM session, with web search, not shown the first flags) then rated a random sample of 60 (`data/label_audit_second_rater_sample.json`, seed 20261130). The two agreed on keep-versus-drop for 53 of 60 (88%, Cohen's kappa 0.74). The first rater was the stricter one: it dropped 23 of the 60, the second 18. Of the 7 disagreements, 3 were questions built on invented inputs that the first rater called unanswerable and the second accepted because the stated answer looked plausible, and 4 were answers off by roughly 10x to 30x that one rater called wrong and the other doubtful. No flag was changed after the comparison. The eval uses the first rater's flags; the stricter choice costs some sample size, not validity.
- The reviewer is a language model of the same family as the model being evaluated. Items kept are therefore ones where that family's knowledge and the stated answer roughly agree, which makes absolute scores (accuracy, coverage) look better than they would on untouched data. The comparison between methods is not affected in an obvious way, because every method is scored on the same items and the selection was made before any forecast.
- The threshold is one order of magnitude. Stated answers that are off by 2x to 10x remain and add noise.
- Errors in the other direction are possible: a stated answer flagged as wrong that is in fact right. Those cost sample size, not validity.
