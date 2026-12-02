import io
import unittest

import pymupdf
from PIL import Image

from native_layout_review import attach_layout_review, page_candidates, MAX_LINES


class LayoutReviewTest(unittest.TestCase):
    def setUp(self):
        self.pdf=pymupdf.open()
        p=self.pdf.new_page(width=600,height=800)
        p.insert_text((40,70),"Complete:")
        p.draw_line((105,70),(210,70),color=(0,0,0),width=.5)
        p.insert_text((40,120),"Example")
        p.draw_line((40,120),(90,120),color=(0,0,0),width=.5)
        p.draw_line((40,160),(200,160),color=(1,0,0),width=.5)
        p.draw_line((40,180),(200,180),color=(0,0,0),width=2)
        buf=io.BytesIO()
        Image.new("RGB",(30,30),"red").save(buf,format="PNG")
        p.insert_image(pymupdf.Rect(200,200,230,230),stream=buf.getvalue())
        self.pdf.new_page(width=600,height=800)

    def tearDown(self):self.pdf.close()

    def test_candidate_not_inserted_into_text(self):
        extraction={"text_content":"[[PAGE 1]]\nComplete:\nExample","elements":[]}
        result=attach_layout_review(extraction,self.pdf,(1,1))
        self.assertEqual(result["text_content"],"[[PAGE 1]]\nComplete:\nExample")
        self.assertEqual(result["elements"],[])
        review=result["hybrid_evidence"]["native_layout_review"]
        self.assertTrue(review["review_only"])
        p=review["pages"][0]
        self.assertEqual(p["page_number"],1)
        self.assertEqual(p["line_candidate_count"],2)
        self.assertIn("POSSIBLE_RESPONSE_LINE",[r["role"] for r in p["line_candidates"]])
        self.assertIn("OVERLAPPING_TEXT_REVIEW",[r["role"] for r in p["line_candidates"]])
        self.assertEqual(p["raster_fragment_count"],1)

    def test_actual_crop_requires_review(self):
        p=self.pdf[0];p.set_cropbox(pymupdf.Rect(0,0,590,790))
        self.assertEqual(page_candidates(p)["status"],"GEOMETRY_REVIEW_REQUIRED")

    def test_empty_page_does_not_invent_content(self):
        extraction={"text_content":"","elements":[]}
        self.assertEqual(attach_layout_review(extraction,self.pdf,(2,2)),extraction)
        self.assertNotIn("hybrid_evidence",extraction)

    def test_candidate_limit(self):
        p=self.pdf[1]
        for i in range(MAX_LINES+3):
            p.draw_line((40,20+2*i),(80,20+2*i),color=(0,0,0),width=.5)
        r=page_candidates(p)
        self.assertEqual(len(r["line_candidates"]),MAX_LINES)
        self.assertEqual(r["line_candidate_count"],MAX_LINES+3)
        self.assertTrue(r["truncated"])


if __name__=="__main__":
    unittest.main()
