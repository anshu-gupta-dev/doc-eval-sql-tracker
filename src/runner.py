"""CLI runner comparing baseline vs. fixed extractors and storing history in SQLite."""

import argparse
import json
from pathlib import Path
from typing import Any, Callable, Dict, List

from .comparator import compare_outputs
from .db import EvalDatabase
from .extractors import extract_v1_baseline, extract_v2_fixed


EXTRACTORS: Dict[str, Callable[[str], Dict[str, Any]]] = {
    "v1-baseline": extract_v1_baseline,
    "v2-fixed": extract_v2_fixed,
}


def run_evaluation(
    dataset_path: str | Path,
    version: str,
    db: EvalDatabase,
) -> Dict[str, Any]:
    """Run one extractor version against the golden dataset and save results to SQLite."""
    if version not in EXTRACTORS:
        raise ValueError(f"Unknown extractor version '{version}'. Choose from {list(EXTRACTORS)}.")

    cases = json.loads(Path(dataset_path).read_text(encoding="utf-8"))
    extractor_fn = EXTRACTORS[version]

    case_results: List[Dict[str, Any]] = []
    for case in cases:
        actual = extractor_fn(case["input_text"])
        diff = compare_outputs(case["expected"], actual)
        case_results.append(
            {
                "case_id": case["case_id"],
                "actual": actual,
                **diff,
            }
        )

    run_id = db.record_run(version=version, case_results=case_results)
    passed = sum(1 for r in case_results if r["passed"])
    return {
        "run_id": run_id,
        "version": version,
        "total_cases": len(case_results),
        "passed_cases": passed,
        "pass_rate": round((passed / len(case_results)) * 100.0, 2) if case_results else 0.0,
        "case_results": case_results,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate document extractors and track results in SQLite.")
    parser.add_argument("--dataset", default="data/golden_dataset.json", help="Path to golden_dataset.json")
    parser.add_argument("--db", default="eval_history.db", help="Path to SQLite DB file")
    parser.add_argument(
        "--versions",
        nargs="+",
        default=["v1-baseline", "v2-fixed"],
        help="Extractor versions to run and compare",
    )
    args = parser.parse_args()

    db = EvalDatabase(args.db)
    for version in args.versions:
        report = run_evaluation(args.dataset, version, db)
        print(f"\n=== {version} (run_id={report['run_id']}) | Pass rate: {report['pass_rate']}% ===")
        for item in report["case_results"]:
            status = "PASS" if item["passed"] else f"FAIL ({item['primary_cause']})"
            print(f"  - {item['case_id']}: {status}")
            for mismatch in item["mismatches"]:
                print(f"      * {mismatch['detail']}")

    print("\n=== SQL Run Summary (via pandas) ===")
    print(db.get_run_summary_df().to_string(index=False))
    print("\n=== Error Breakdown by Version (via SQL + pandas) ===")
    print(db.get_error_breakdown_df().to_string(index=False))


if __name__ == "__main__":
    main()
