"""Prompts. Versioned: changing any text here changes cache keys and must be
recorded in eval/PREREGISTRATION.md before a confirmatory run.

All interval-producing prompts share CALIBRATION_NOTE word for word, so the
only difference between the direct and decomposed methods is the
decomposition itself."""

PROMPT_VERSION = "2026-11-28.2"

SYSTEM = "You are a careful quantitative estimator. You reply with a single JSON object and nothing else."

CALIBRATION_NOTE = (
    "Quantiles mean: the 5th percentile is a value you are 95% sure the true answer is above; the "
    "95th percentile is a value you are 95% sure it is below. Over many questions, the true answer "
    "should fall between your 5th and 95th percentiles 90% of the time, and between your 25th and "
    "75th percentiles 50% of the time. Do not look anything up; use what you know."
)


def unit_phrase(unit: str) -> str:
    return f"in {unit}" if unit.strip() else "as a plain number (a count or dimensionless quantity)"


def direct_point(question: str, unit: str) -> str:
    return (f"Question: {question}\n\nGive your single best estimate of the answer {unit_phrase(unit)}.\n"
            'Reply with JSON: {"estimate": <number>}')


def direct_quantiles(question: str, unit: str) -> str:
    return (f"Question: {question}\n\nGive your uncertainty about the answer {unit_phrase(unit)} as quantiles.\n"
            f"{CALIBRATION_NOTE}\n\n"
            'Reply with JSON: {"quantiles": {"5": <n>, "25": <n>, "50": <n>, "75": <n>, "95": <n>}}')


def decompose(question: str, unit: str) -> str:
    return f"""Question: {question}

Estimate the answer {unit_phrase(unit)} by decomposition.

1. Break the answer into 2 to 6 input quantities, each easier to estimate than the answer itself.
2. For each input give quantiles. {CALIBRATION_NOTE}
3. Write a formula that combines the inputs into the answer {unit_phrase(unit)}. Use only the input
   names, numbers, + - * / ** and log/exp/sqrt/min/max. Put any unit-conversion constants in the
   formula explicitly.
4. For pairs of inputs whose estimation errors are linked (if you are too high on one you are
   likely too high or too low on the other), give a Spearman rank correlation between -0.9 and 0.9.
   Omit pairs that are unrelated.
5. Finally, give your own quantiles for the answer itself {unit_phrase(unit)}, combining the inputs
   in your head.

Reply with JSON:
{{
  "variables": [
    {{"name": "snake_case_name", "description": "...", "unit": "...", "lower_bound": 0,
      "quantiles": {{"5": <n>, "25": <n>, "50": <n>, "75": <n>, "95": <n>}}}}
  ],
  "formula": "a * b / c",
  "correlations": [{{"a": "name1", "b": "name2", "spearman": 0.3, "reason": "..."}}],
  "answer_quantiles": {{"5": <n>, "25": <n>, "50": <n>, "75": <n>, "95": <n>}}
}}
Use "lower_bound": null only for inputs that can be negative."""
