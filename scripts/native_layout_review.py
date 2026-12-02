"""Review-only PDF geometry. Native lines and raster fragments are not answers.

This never inserts underscores, infers item boundaries, or creates figures.
All geometry is derived from the preserved original and kept in private evidence.
"""
from __future__ import annotations

import math
import pymupdf

from native_pdf_review import simple_geometry

MAX_LINES = 256
MAX_RASTERS = 128


def normalized_rect(box, page):
    w,h=page.rect.width,page.rect.height
    return [round(box.x0/w,6),round(box.y0/h,6),round(box.x1/w,6),round(box.y1/h,6)]


def page_candidates(page):
    if not simple_geometry(page):
        return {"status":"GEOMETRY_REVIEW_REQUIRED","line_candidates":[],"raster_fragments":[]}
    words=[pymupdf.Rect(w[:4]) for w in page.get_text("words")]
    lines=[]
    seen=set()
    total=0
    for path in page.get_drawings():
        color=path.get("color")
        width=path.get("width")
        if path.get("type") not in ("s","fs") or not isinstance(width,(float,int)) or not .2<=width<=.9:
            continue
        if not color or len(color)!=3 or max(color)>.2:
            continue
        for item in path.get("items",[]):
            if item[0]!="l":
                continue
            a,b=item[1:3]
            if not all(math.isfinite(v) for v in (a.x,a.y,b.x,b.y)) or abs(a.y-b.y)>.08:
                continue
            left,right=sorted((a.x,b.x)); y=(a.y+b.y)/2
            if right-left<8 or right-left>page.rect.width*.8 or not (0<=left<right<=page.rect.width and 0<=y<=page.rect.height):
                continue
            key=tuple(round(v,1) for v in (left,y,right))
            if key in seen:
                continue
            seen.add(key);total+=1
            if len(lines)>=MAX_LINES:
                continue
            band=pymupdf.Rect(left,max(0,y-9),right,min(page.rect.height,y+2))
            intersects=any((band & w).get_area()>.25*w.get_area() for w in words if not w.is_empty)
            nearby=any(abs((w.y0+w.y1)/2-(y-3))<7 and w.x1>=left-30 and w.x0<=right+30 for w in words)
            role="OVERLAPPING_TEXT_REVIEW" if intersects else "POSSIBLE_RESPONSE_LINE" if nearby else "UNASSIGNED_RULE_REVIEW"
            lines.append({"line":normalized_rect(pymupdf.Rect(left,y,right,y),page),"role":role})
    rasters=[]
    raster_count=0
    for info in page.get_image_info():
        rect=pymupdf.Rect(info["bbox"])
        if rect.is_empty or not all(math.isfinite(v) for v in rect) or not page.rect.contains(rect):
            continue
        raster_count+=1
        if len(rasters)<MAX_RASTERS:
            rasters.append(normalized_rect(rect,page))
    return {"status":"REVIEW_ONLY","coordinate_space":"RELATIVE_TOP_LEFT",
            "line_candidates":lines,"line_candidate_count":total,
            "raster_fragments":rasters,"raster_fragment_count":raster_count,
            "truncated":total>MAX_LINES or raster_count>MAX_RASTERS}


def attach_layout_review(extraction,pdf,page_range):
    start,end=page_range or (1,len(pdf))
    if not 1<=start<=end<=len(pdf):
        raise RuntimeError("PDF layout review page inventory mismatch.")
    pages=[]
    for number in range(start,end+1):
        candidate=page_candidates(pdf[number-1])
        if candidate["status"]!="REVIEW_ONLY" or candidate["line_candidates"] or candidate["raster_fragments"]:
            pages.append({"page_number":number,**candidate})
    if not pages:
        return extraction
    hybrid=extraction.setdefault("hybrid_evidence",{})
    hybrid.setdefault("contract","EXTRACTION_CONTRACT_V1")
    hybrid["native_layout_review"]={"contract":"NATIVE_LAYOUT_REVIEW_V1","review_only":True,"pages":pages}
    return extraction
