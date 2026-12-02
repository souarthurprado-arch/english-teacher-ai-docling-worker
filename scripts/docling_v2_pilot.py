#!/usr/bin/env python3
"""Local, evidence-only Docling comparison. No Supabase, OIDC or Actions."""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import math
import os
from pathlib import Path
import time
from urllib.request import Request, build_opener, ProxyHandler, HTTPRedirectHandler
from urllib.parse import urlsplit

from pypdf import PdfReader, PdfWriter

PROFILES = {
    "standard": {"pipeline": "standard", "do_ocr": True, "do_table_structure": True, "table_mode": "accurate"},
    "500m": {"pipeline": "vlm", "vlm_pipeline_preset": "granite_docling_v2_500m"},
    "2b": {"pipeline": "vlm", "vlm_pipeline_preset": "granite_docling_v2_2b"},
}
SERVE_VERSION = "1.41.0"
MAX_PAGE_BYTES = 20 * 1024 * 1024
MAX_RESPONSE_BYTES = 32 * 1024 * 1024


def endpoint(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "::1"} or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path not in {"", "/"}:
        raise ValueError("Only a trusted loopback Docling Serve endpoint is allowed.")
    return url.rstrip("/") + "/v1/convert/source"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_body(page: bytes, profile: str) -> dict:
    if not page or len(page) > MAX_PAGE_BYTES:
        raise ValueError("Page input outside pilot size limit.")
    return {
        "sources": [{"kind": "file", "filename": "page.pdf", "base64_string": base64.b64encode(page).decode("ascii")}],
        "target": {"kind": "inbody"},
        "options": {
            "from_formats": ["pdf"],
            "to_formats": ["json", "text", "doclang"],
            "image_export_mode": "placeholder",
            "include_images": False,
            "include_page_images": False,
            "abort_on_error": True,
            "document_timeout": 900,
            **PROFILES[profile],
        },
    }


def convert(url: str, page: bytes, profile: str) -> dict:
    opener = build_opener(ProxyHandler({}), NoRedirect())
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    key = os.environ.get("ETA_LOCAL_DOCLING_API_KEY")
    if key:
        headers["X-Api-Key"] = key
    req = Request(endpoint(url), data=json.dumps(request_body(page, profile)).encode(), headers=headers, method="POST")
    with opener.open(req, timeout=960) as response:
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ValueError("Response outside pilot size limit.")
    return json.loads(raw)


def valid_bbox(box: dict, size: dict) -> bool:
    if not isinstance(box, dict) or box.get("coord_origin") not in {"TOPLEFT", "BOTTOMLEFT"}:
        return False
    if any(type(box.get(k)) not in (int, float) or not math.isfinite(box[k]) for k in ("l", "t", "r", "b")):
        return False
    l, r = sorted((box["l"], box["r"]))
    t, b = sorted((box["t"], box["b"]))
    return 0 <= l < r <= size["width"] * 1.000001 and 0 <= t < b <= size["height"] * 1.000001


def inspect_result(result: dict) -> dict:
    if not isinstance(result, dict) or result.get("status") != "success" or result.get("errors"):
        raise ValueError("Incomplete conversion; keep in recovery.")
    wrapped = result.get("document")
    if not isinstance(wrapped, dict):
        raise ValueError("Missing document.")
    doc = wrapped.get("json_content")
    if isinstance(doc, str):
        doc = json.loads(doc)
    if not isinstance(doc, dict) or not isinstance(doc.get("pages"), dict) or set(doc["pages"]) != {"1"}:
        raise ValueError("Ambiguous single-page provenance.")
    size = doc["pages"]["1"].get("size") if isinstance(doc["pages"]["1"], dict) else None
    if not isinstance(size, dict) or any(type(size.get(k)) not in (int, float) or not math.isfinite(size[k]) or size[k] <= 0 for k in ("width", "height")):
        raise ValueError("Missing page dimensions.")
    counts = {}
    for name in ("texts", "tables", "pictures"):
        elements = doc.get(name)
        if not isinstance(elements, list):
            raise ValueError(f"Missing element list: {name}")
        counts[name] = len(elements)
        for element in elements:
            prov = element.get("prov") if isinstance(element, dict) else None
            if not isinstance(prov, list) or not prov or any(
                not isinstance(p, dict) or p.get("page_no") != 1 or not valid_bbox(p.get("bbox"), size)
                for p in prov
            ):
                raise ValueError("Element without unambiguous page geometry.")
    if not sum(counts.values()):
        raise ValueError("No detected elements; manually check original.")
    return {"schema_version": doc.get("version"), "counts": counts}


def write_private(path: Path, data: dict):
    with open(path, "x", encoding="utf-8", opener=lambda p, flags: os.open(p, flags, 0o600)) as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")


def page_bytes(reader: PdfReader, index: int) -> bytes:
    writer = PdfWriter()
    writer.add_page(reader.pages[index])
    stream = io.BytesIO()
    writer.write(stream)
    return stream.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--pages", required=True, help="Comma-separated physical page numbers, starting at 1.")
    parser.add_argument("--profiles", default="standard,500m", help="Add 2b only for pages requiring recovery.")
    parser.add_argument("--url", default="http://127.0.0.1:5001")
    parser.add_argument("--output", required=True, type=Path, help="New private directory outside the repository.")
    args = parser.parse_args()
    endpoint(args.url)
    selected = list(dict.fromkeys(int(v) for v in args.pages.split(",")))
    profiles = list(dict.fromkeys(args.profiles.split(",")))
    if not selected or len(selected) > 30 or any(p not in PROFILES for p in profiles):
        parser.error("Select at most 30 pages and known profiles.")
    reader = PdfReader(args.pdf)
    if any(p < 1 or p > len(reader.pages) for p in selected):
        parser.error("Page outside the source PDF.")
    if args.output.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        parser.error("Keep private evidence outside the repository.")
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    with args.pdf.open("rb") as source:
        source_sha = hashlib.file_digest(source, "sha256").hexdigest()
    report = {"contract": "DOCLING_V2_PILOT_V1", "source_sha256": source_sha,
              "source_page_count": len(reader.pages), "expected_serve_version": SERVE_VERSION,
              "release_approved": False, "results": []}
    for number in selected:
        page = page_bytes(reader, number - 1)
        for profile in profiles:
            start = time.monotonic()
            record = {"pdf_page": number, "profile": profile, "options": PROFILES[profile],
                      "single_page_sha256": hashlib.sha256(page).hexdigest(), "status": "RECOVERY"}
            try:
                result = convert(args.url, page, profile)
                file = f"page-{number:04d}-{profile}.json"
                write_private(args.output / file, result)
                record["raw_response"] = file
                with (args.output / file).open("rb") as raw_response:
                    record["raw_response_sha256"] = hashlib.file_digest(raw_response, "sha256").hexdigest()
                record.update(inspect_result(result))
                record["status"] = "AWAITING_EDITORIAL_REVIEW"
            except Exception as exc:
                # No source text, signed URLs or keys in logs.
                record["error_type"] = type(exc).__name__
            record["elapsed_seconds"] = round(time.monotonic() - start, 2)
            report["results"].append(record)
    write_private(args.output / "report.json", report)
    print("Pilot evidence saved; no question approved or imported.")
    return 1 if any(r["status"] == "RECOVERY" for r in report["results"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
