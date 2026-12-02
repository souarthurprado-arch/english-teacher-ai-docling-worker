"""Conservative source reconciliation for born-digital PDF pages.

Native PDF text and embedded raster coordinates are independent evidence.
Never invent a transcription, discard OCR evidence, or approve an item.
"""
from __future__ import annotations

from copy import deepcopy
import math
import re
from typing import Any

import pymupdf


def normalized_text(value: str) -> str:
    return " ".join(value.split())


def page_texts(value: str) -> dict[int, str]:
    pages: dict[int, str] = {}
    for part in re.split(r"(?m)^\[\[PAGE ([1-9]\d*)\]\]\s*\n", value)[1:][::2]:
        if int(part) in pages:
            raise RuntimeError("Ambiguous native PDF page markers; evidence requires recovery.")
        pages[int(part)] = ""
    parts = re.split(r"(?m)^\[\[PAGE ([1-9]\d*)\]\]\s*\n", value)
    if parts[0].strip():
        return {}
    for i in range(1, len(parts), 2):
        pages[int(parts[i])] = parts[i+1].strip()
    return pages


def rect_for_box(box: dict, page: pymupdf.Page) -> pymupdf.Rect:
    w, h = page.rect.width, page.rect.height
    x, y = float(box["x"]), float(box["y"])
    return pymupdf.Rect(x*w, y*h, (x+float(box["width"]))*w, (y+float(box["height"]))*h)


def intersection(a: pymupdf.Rect, b: pymupdf.Rect) -> float:
    return (a & b).get_area()


def simple_geometry(page: pymupdf.Page) -> bool:
    # PDF producers round equivalent page boxes independently. Accept only
    # negligible numerical differences, not an actual cropped or rotated page.
    tolerance_pt = 0.02
    crop, media, rect = page.cropbox, page.mediabox, page.rect
    if page.rotation != 0 or rect.x0 != 0 or rect.y0 != 0:
        return False
    if not all(math.isfinite(v) for box in (crop, media, rect) for v in box):
        return False
    return (rect.width > 0 and rect.height > 0
            and max(abs(a-b) for a,b in zip(crop,media)) <= tolerance_pt
            and abs(rect.width-crop.width) <= tolerance_pt
            and abs(rect.height-crop.height) <= tolerance_pt)


def native_candidate_pages(pdf: pymupdf.Document, page_range: tuple[int,int]) -> list[int]:
    """Only pages with native text plus raster images need the second pass."""
    start, end = page_range
    if start < 1 or end < start or end > len(pdf):
        raise RuntimeError("PDF page inventory mismatch; evidence requires recovery.")
    result = []
    for number in range(start, end+1):
        page = pdf[number-1]
        if simple_geometry(page) and page.get_text().strip() and page.get_image_info():
            result.append(number)
    return result


def reconcile_pdf(extraction: dict[str,Any], pdf: pymupdf.Document,
                  native: dict[int, dict[str,Any]]) -> dict[str,Any]:
    """Retain OCR hypotheses in private evidence and mark every disagreement.

    Expand a picture only to an unambiguous embedded raster which contains
    it, does not occupy most of the page, and has no overlapping competing
    picture, table or native text outside the detected region. Vector artwork,
    rotated/cropped pages and ambiguous layouts keep the original coordinates.
    """
    result = deepcopy(extraction)
    elements = result.get("elements", [])
    current = page_texts(str(result.get("text_content") or ""))
    records = []
    reasons = []
    for number, baseline in native.items():
        page = pdf[number-1]
        if not simple_geometry(page):
            continue
        previous = current.get(number, "")
        baseline_text = page_texts(str(baseline.get("text_content") or "")).get(number, "")
        original = normalized_text(page.get_text(sort=False))
        if not original:
            continue
        # Never reorder a page's native text or replace table-aware evidence.
        baseline_elements = [e for e in baseline.get("elements", []) if e.get("page_number")==number]
        page_elements = [e for e in elements if e.get("page_number")==number]
        has_table = any(e.get("kind")=="TABLE" for e in page_elements+baseline_elements)
        verified = bool(baseline_text) and normalized_text(baseline_text)==original and not has_table
        changed = normalized_text(previous)!=normalized_text(baseline_text)
        record: dict[str,Any] = {"page_number":number, "native_text_verified":verified,
                               "ocr_text_disagreed":changed, "picture_adjustments":[]}
        if changed or not verified:
            reasons.append(f"p{number}:native_ocr_review_required")
            # Source evidence stays private and bounded by existing compaction.
            record["ocr_text"] = previous
            record["native_candidate_text"] = baseline_text
            record["ocr_text_elements"] = [deepcopy(e) for e in page_elements if e.get("kind")=="TEXT"]
        if changed and verified and number in current:
            current[number]=baseline_text
            replacements = [deepcopy(e) for e in baseline_elements if e.get("kind")=="TEXT"]
            elements = [e for e in elements if not (e.get("page_number")==number and e.get("kind")=="TEXT")]
            if any(e.get("kind")=="TEXT" for e in page_elements):
                elements.extend(replacements)
            record["primary_text"]="NATIVE_VERIFIED"
        else:
            record["primary_text"]="DOCLING_OCR"
        # Compare only positive, finite source boxes on a simple page.
        pictures = [e for e in elements if e.get("page_number")==number and e.get("kind")=="PICTURE"]
        rasters=[]
        for info in page.get_image_info():
            rect = pymupdf.Rect(info["bbox"])
            if rect.is_empty or not all(math.isfinite(v) for v in rect):
                continue
            if not page.rect.contains(rect) or rect.get_area() > page.rect.get_area()*0.75:
                continue
            if not any(rect==other for other in rasters):
                rasters.append(rect)
        native_words=[pymupdf.Rect(w[:4]) for w in page.get_text("words")]
        original_boxes=[(e,rect_for_box(e["bbox"],page)) for e in pictures if isinstance(e.get("bbox"),dict)]
        for item, detected in original_boxes:
            if detected.is_empty:
                continue
            matches=[r for r in rasters if intersection(r,detected)>=0.995*detected.get_area()]
            if len(matches)!=1:
                continue
            raster=matches[0]
            if raster.get_area() <= detected.get_area()*1.005:
                continue
            if any(other is not item and intersection(raster,box)>0 for other,box in original_boxes):
                continue
            if any(other != raster and intersection(other,raster)>0 for other in rasters):
                continue
            if any(intersection(raster,w)>intersection(detected,w)+0.1 for w in native_words):
                continue
            if any(e.get("page_number")==number and e.get("kind")=="TABLE" and
                   intersection(raster,rect_for_box(e["bbox"],page))>0
                   for e in elements if isinstance(e.get("bbox"),dict)):
                continue
            original_box=deepcopy(item["bbox"])
            item["bbox"]={"x":raster.x0/page.rect.width,"y":raster.y0/page.rect.height,
                         "width":raster.width/page.rect.width,"height":raster.height/page.rect.height,
                         "coordinate_space":"RELATIVE_TOP_LEFT"}
            record["picture_adjustments"].append({"source_ref":item["source_ref"],
                                                  "docling_bbox":original_box,
                                                  "native_raster_bbox":deepcopy(item["bbox"])})
        records.append(record)
    if not records:
        return result
    # Preserve original page order and leave non-candidate pages unchanged.
    if current:
        result["text_content"]="\n\n".join(f"[[PAGE {n}]]\n{text}" for n,text in sorted(current.items()))
    result["elements"]=elements
    compact=result.get("compaction")
    if isinstance(compact,dict):
        compact["text_chars"]=len(result["text_content"])
        compact["text_geometry_elements"]=sum(e.get("kind")=="TEXT" for e in elements)
    hybrid=result.setdefault("hybrid_evidence", {})
    hybrid.setdefault("contract","EXTRACTION_CONTRACT_V1")
    hybrid["native_pdf_review"]={"contract":"NATIVE_PDF_REVIEW_V1","pages":records}
    consensus=hybrid.setdefault("consensus",{"status":"SINGLE_ENGINE","material_disagreement":False,"engines":["docling"]})
    if reasons:
        consensus["status"]="DISAGREED"
        consensus["material_disagreement"]=True
        consensus["material_reasons"]=list(dict.fromkeys([*consensus.get("material_reasons",[]),*reasons]))
    return result
