#!/usr/bin/env python3
from hybrid_extraction import consensus


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAIL: {message}")


base = {
    "elements": [{"kind": "TEXT", "page_number": 1}],
    "text_content": "[[PAGE 1]]\nComplete exercise 1 with 4 words.",
}
matching = {
    "status": "SUCCESS",
    "elements": [{"kind": "TEXT", "page_number": 1}],
    "text_content": "[[PAGE 1]]\nComplete exercise 1 with 4 words.",
}
result = consensus(base, matching)
require(result["status"] == "AGREED", "matching page must agree")
require(result["page_consensus"][0]["status"] == "AGREED", "page must agree")

numeric_conflict = {
    "status": "SUCCESS",
    "elements": [{"kind": "TEXT", "page_number": 1}],
    "text_content": "[[PAGE 1]]\nComplete exercise 1 with 5 words.",
}
result = consensus(base, numeric_conflict)
require(result["status"] == "DISAGREED", "numeric conflict must disagree")
require(result["material_disagreement"] is True, "numeric conflict must be material")
require("p1:numeric_token_mismatch" in result["material_reasons"], "reason must identify page")

# One short, materially different page must not be hidden by a long shared page.
long_shared = "The children read the story and answer the questions. " * 100
left = {"text_content": f"[[PAGE 1]]\n{long_shared}\n[[PAGE 2]]\nChoose the adjective blue.", "elements": []}
right = {"status": "SUCCESS", "text_content": f"[[PAGE 1]]\n{long_shared}\n[[PAGE 2]]\nWrite about your weekend.", "elements": []}
result = consensus(left, right)
require(result["text_similarity"] >= 0.82, "fixture must have high overall similarity")
require(result["status"] == "DISAGREED", "page conflict must override document similarity")
require(result["material_disagreement"] is True, "page conflict must be material")
require("p2:text_similarity_below_threshold" in result["material_reasons"], "reason must identify conflicting page")
require(result["page_consensus"][0]["status"] == "AGREED", "unaffected page remains agreed")
require(result["page_consensus"][1]["status"] == "DISAGREED", "conflicting page remains disagreed")

# Missing non-numeric page text also produces a page conflict.
right["text_content"] = f"[[PAGE 1]]\n{long_shared}"
result = consensus(left, right)
require(result["status"] == "DISAGREED", "missing textual page must not be masked")
require("p2:text_similarity_below_threshold" in result["material_reasons"], "missing page is traceable")

# Explicitly unavailable secondary engine is not a contradictory engine.
result = consensus(base, {"status": "UNAVAILABLE"})
require(result["status"] == "SINGLE_ENGINE", "unavailable secondary engine remains single-engine")
require(result["material_disagreement"] is False, "no conflict inferred from unavailable engine")

print("PASS: hybrid consensus tests")
