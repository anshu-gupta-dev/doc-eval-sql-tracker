"""Tests for mismatch diagnosis, bug-fix verification, SQLite + pandas queries, and REST API client."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading

import pytest

from src.comparator import compare_outputs
from src.db import EvalDatabase
from src.extractors import ExtractorAPIError, call_rest_extractor
from src.runner import run_evaluation


class _MockExtractorHandler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        text = payload.get("text", "")
        if text == "TRIGGER_500":
            self.send_response(500)
            self.end_headers()
            return
        if text == "TRIGGER_BAD_JSON":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{broken")
            return

        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(
            json.dumps({"extracted": {"vendor": "Acme AI", "amount": 20000.0}}).encode("utf-8")
        )

    def log_message(self, format: str, *args: object) -> None:
        return


@pytest.fixture(scope="module")
def mock_extractor_url():
    server = ThreadingHTTPServer(("127.0.0.1", 0), _MockExtractorHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{port}/extract"
    server.shutdown()
    server.server_close()


def test_comparator_identifies_mismatch_causes() -> None:
    expected = {"vendor": "Acme", "date": "2026-12-24", "amount": 20000.0, "tax": 0.0}
    actual = {"vendor": "Acme", "date": "24/12/2026", "amount": None, "extra": "junk"}

    diff = compare_outputs(expected, actual)
    assert diff["passed"] is False
    causes = {m["field"]: m["cause"] for m in diff["mismatches"]}
    assert causes["date"] == "FORMAT_MISMATCH"
    assert causes["amount"] == "NULL_VALUE"
    assert causes["tax"] == "MISSING_FIELD"
    assert causes["extra"] == "EXTRA_HALLUCINATED_FIELD"


def test_v1_baseline_fails_and_v2_fixed_passes_in_sqlite(tmp_path: Path) -> None:
    dataset = Path(__file__).resolve().parent.parent / "data" / "golden_dataset.json"
    db = EvalDatabase(tmp_path / "eval.db")

    v1_report = run_evaluation(dataset, "v1-baseline", db)
    v2_report = run_evaluation(dataset, "v2-fixed", db)

    assert v1_report["pass_rate"] < 50.0
    assert v2_report["pass_rate"] == 100.0

    summary_df = db.get_run_summary_df()
    assert list(summary_df["version"]) == ["v1-baseline", "v2-fixed"]
    assert float(summary_df.loc[summary_df["version"] == "v2-fixed", "pass_rate"].iloc[0]) == 100.0

    breakdown_df = db.get_error_breakdown_df()
    assert not breakdown_df.empty
    assert "PASS" in set(breakdown_df["primary_cause"])


def test_rest_extractor_client_checks_status_and_json(mock_extractor_url: str) -> None:
    extracted = call_rest_extractor(mock_extractor_url, "Vendor: Acme AI")
    assert extracted["amount"] == 20000.0

    with pytest.raises(ExtractorAPIError, match="HTTP 500"):
        call_rest_extractor(mock_extractor_url, "TRIGGER_500")

    with pytest.raises(ExtractorAPIError, match="invalid JSON"):
        call_rest_extractor(mock_extractor_url, "TRIGGER_BAD_JSON")
