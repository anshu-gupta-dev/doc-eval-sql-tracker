"""Baseline (buggy) and fixed document extractors, plus a REST extractor client."""

from datetime import datetime
import re
from typing import Any, Dict, Optional
import requests


class ExtractorAPIError(Exception):
    """Raised when calling an external extraction REST API fails."""


def extract_v1_baseline(text: str) -> Dict[str, Any]:
    """Intentional v1 baseline with 3 common bugs for testing/eval demonstration:
    1. Fails to strip commas from currency values (e.g. '20,000' -> None).
    2. Leaves DD/MM/YYYY and DD-MM-YYYY dates un-normalized.
    3. Omits 'tax' key instead of defaulting missing optional tax to 0.0.
    """
    result: Dict[str, Any] = {}
    vendor_match = re.search(r"^Vendor:\s*(.+)$", text, flags=re.MULTILINE)
    if vendor_match:
        result["vendor"] = vendor_match.group(1).strip()

    date_match = re.search(r"^Date:\s*(.+)$", text, flags=re.MULTILINE)
    if date_match:
        result["date"] = date_match.group(1).strip()

    amount_match = re.search(r"^Stipend:\s*₹?\s*([0-9,\.]+)$", text, flags=re.MULTILINE)
    if amount_match:
        try:
            result["amount"] = float(amount_match.group(1))
        except ValueError:
            result["amount"] = None

    tax_match = re.search(r"^Tax:\s*₹?\s*([0-9,\.]+)$", text, flags=re.MULTILINE)
    if tax_match:
        try:
            result["tax"] = float(tax_match.group(1))
        except ValueError:
            result["tax"] = None

    return result


def _normalize_date(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    cleaned = raw.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return cleaned


def _parse_money(raw: Optional[str]) -> Optional[float]:
    if not raw:
        return None
    try:
        return round(float(raw.replace(",", "").strip()), 2)
    except ValueError:
        return None


def extract_v2_fixed(text: str) -> Dict[str, Any]:
    """Fixed v2 extractor handling comma numbers, date formats, and default tax."""
    vendor_match = re.search(r"^Vendor:\s*(.+)$", text, flags=re.MULTILINE)
    date_match = re.search(r"^Date:\s*(.+)$", text, flags=re.MULTILINE)
    amount_match = re.search(r"^Stipend:\s*₹?\s*([0-9,\.]+)$", text, flags=re.MULTILINE)
    tax_match = re.search(r"^Tax:\s*₹?\s*([0-9,\.]+)$", text, flags=re.MULTILINE)

    tax_val = _parse_money(tax_match.group(1)) if tax_match else 0.0
    return {
        "vendor": vendor_match.group(1).strip() if vendor_match else None,
        "date": _normalize_date(date_match.group(1)) if date_match else None,
        "amount": _parse_money(amount_match.group(1)) if amount_match else None,
        "tax": 0.0 if tax_val is None else tax_val,
    }


def call_rest_extractor(endpoint_url: str, input_text: str, timeout: float = 5.0) -> Dict[str, Any]:
    """Call an HTTP REST endpoint for document extraction and validate its JSON response."""
    try:
        response = requests.post(endpoint_url, json={"text": input_text}, timeout=timeout)
    except requests.RequestException as exc:
        raise ExtractorAPIError(f"Network error calling {endpoint_url}: {exc}") from exc

    if response.status_code != 200:
        raise ExtractorAPIError(f"Extractor API returned HTTP {response.status_code}")

    try:
        payload = response.json()
    except ValueError as exc:
        raise ExtractorAPIError("Extractor API returned invalid JSON") from exc

    if not isinstance(payload, dict) or "extracted" not in payload or not isinstance(payload["extracted"], dict):
        raise ExtractorAPIError("Response JSON missing 'extracted' dictionary")

    return payload["extracted"]
