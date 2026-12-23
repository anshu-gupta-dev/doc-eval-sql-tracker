"""Compare expected vs. actual extraction outputs and diagnose mismatch causes."""

import re
from typing import Any, Dict, List


DATE_ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def compare_outputs(expected: Dict[str, Any], actual: Dict[str, Any]) -> Dict[str, Any]:
    """Compare expected and actual dictionaries and classify every mismatch cause."""
    mismatches: List[Dict[str, Any]] = []

    for field, exp_val in expected.items():
        if field not in actual:
            mismatches.append(
                {
                    "field": field,
                    "expected": exp_val,
                    "actual": None,
                    "cause": "MISSING_FIELD",
                    "detail": f"Expected field '{field}' was omitted from output.",
                }
            )
            continue

        act_val = actual[field]
        if exp_val == act_val:
            continue

        if act_val is None and exp_val is not None:
            cause = "NULL_VALUE"
            detail = f"Field '{field}' returned None instead of {exp_val!r}."
        elif isinstance(exp_val, (int, float)) and isinstance(act_val, (int, float)):
            if abs(float(exp_val) - float(act_val)) <= 1e-6:
                continue
            cause = "NUMERIC_DISCREPANCY"
            detail = f"Numeric mismatch for '{field}': expected {exp_val}, got {act_val}."
        elif (
            isinstance(exp_val, str)
            and isinstance(act_val, str)
            and DATE_ISO_RE.match(exp_val)
            and not DATE_ISO_RE.match(act_val)
        ):
            cause = "FORMAT_MISMATCH"
            detail = f"Date '{act_val}' is not normalized to YYYY-MM-DD (expected '{exp_val}')."
        else:
            cause = "VALUE_MISMATCH"
            detail = f"Expected {exp_val!r} for '{field}', got {act_val!r}."

        mismatches.append(
            {
                "field": field,
                "expected": exp_val,
                "actual": act_val,
                "cause": cause,
                "detail": detail,
            }
        )

    for field, act_val in actual.items():
        if field not in expected:
            mismatches.append(
                {
                    "field": field,
                    "expected": None,
                    "actual": act_val,
                    "cause": "EXTRA_HALLUCINATED_FIELD",
                    "detail": f"Unexpected extra field '{field}' emitted.",
                }
            )

    passed = len(mismatches) == 0
    primary_cause = mismatches[0]["cause"] if mismatches else "PASS"
    return {
        "passed": passed,
        "primary_cause": primary_cause,
        "mismatch_count": len(mismatches),
        "mismatches": mismatches,
    }
