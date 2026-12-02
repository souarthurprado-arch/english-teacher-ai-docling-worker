import io
import unittest

import pymupdf
from PIL import Image, ImageDraw

from native_pdf_review import native_candidate_pages, reconcile_pdf, page_texts, simple_geometry


class NativeReviewTest(unittest.TestCase):
    def setUp(self):
        self.pdf=pymupdf.open()
        p=self.pdf.new_page(width=600,height=800)
        p.insert_text((40,50),"Look and write.")
        p.insert_text((40,500),"1. __________")
        img=Image.new("RGB",(300,200),"white")
        ImageDraw.Draw(img).ellipse((50,20,250,180),fill="red")
        buf=io.BytesIO(); img.save(buf,format="PNG")
        p.insert_image(pymupdf.Rect(100,100,400,300),stream=buf.getvalue())
        self.pdf.new_page(width=600,height=800)
        self.box={"x":0.25,"y":0.15,"width":0.3333333333333333,"height":0.2,"coordinate_space":"RELATIVE_TOP_LEFT"}
        self.picture={"kind":"PICTURE","page_number":1,"source_ref":"p1:#/pictures/0","bbox":self.box}
        self.ocr={"text_content":"[[PAGE 1]]\nLook and write.\n6\n1. __________\n\n[[PAGE 2]]\nScanned text",
                  "elements":[self.picture],
                  "hybrid_evidence":{"contract":"EXTRACTION_CONTRACT_V1","consensus":{"status":"AGREED","material_disagreement":False}}}
        self.baseline={"text_content":"[[PAGE 1]]\nLook and write.\n1. __________","elements":[]}

    def tearDown(self): self.pdf.close()

    def test_native_priority_and_full_raster(self):
        self.assertEqual(native_candidate_pages(self.pdf,(1,2)),[1])
        r=reconcile_pdf(self.ocr,self.pdf,{1:self.baseline})
        self.assertEqual(page_texts(r["text_content"])[1],"Look and write.\n1. __________")
        self.assertEqual(page_texts(r["text_content"])[2],"Scanned text")
        audit=r["hybrid_evidence"]["native_pdf_review"]["pages"][0]
        self.assertIn("\n6\n",audit["ocr_text"])
        self.assertTrue(audit["native_text_verified"])
        self.assertEqual(audit["primary_text"],"NATIVE_VERIFIED")
        self.assertTrue(r["hybrid_evidence"]["consensus"]["material_disagreement"])
        self.assertAlmostEqual(r["elements"][0]["bbox"]["x"],100/600)
        self.assertAlmostEqual(r["elements"][0]["bbox"]["width"],300/600)
        self.assertEqual(self.ocr["elements"][0]["bbox"],self.box)

    def test_unverified_baseline_never_replaces_ocr(self):
        candidate={"text_content":"[[PAGE 1]]\nLook and write.","elements":[]}
        r=reconcile_pdf(self.ocr,self.pdf,{1:candidate})
        self.assertEqual(page_texts(r["text_content"])[1],page_texts(self.ocr["text_content"])[1])
        self.assertTrue(r["hybrid_evidence"]["consensus"]["material_disagreement"])

    def test_competing_picture_prevents_expansion(self):
        self.ocr["elements"].append({**self.picture,"source_ref":"p1:#/pictures/1"})
        r=reconcile_pdf(self.ocr,self.pdf,{1:self.baseline})
        self.assertEqual(r["elements"][0]["bbox"],self.box)
        self.assertEqual(r["elements"][1]["bbox"],self.box)

    def test_native_word_in_expansion_prevents_expansion(self):
        self.pdf[0].insert_text((105,110),"Caption")
        r=reconcile_pdf(self.ocr,self.pdf,{1:self.baseline})
        self.assertEqual(r["elements"][0]["bbox"],self.box)

    def test_unmodified_ocr_if_no_native_pages(self):
        self.assertEqual(reconcile_pdf(self.ocr,self.pdf,{}),self.ocr)

    def test_negligible_cropbox_rounding_allowed(self):
        page=self.pdf[0]
        page.set_cropbox(pymupdf.Rect(0.004,0.004,599.996,799.996))
        self.assertTrue(simple_geometry(page))
        self.assertEqual(native_candidate_pages(self.pdf,(1,2)),[1])

    def test_real_cropbox_not_allowed(self):
        self.pdf[0].set_cropbox(pymupdf.Rect(0,0,590,790))
        self.assertFalse(simple_geometry(self.pdf[0]))
        self.assertEqual(native_candidate_pages(self.pdf,(1,2)),[])

    def test_rotated_page_not_selected(self):
        self.pdf[0].set_rotation(90)
        self.assertEqual(native_candidate_pages(self.pdf,(1,2)),[])

    def test_table_prevents_text_replacement(self):
        self.baseline["elements"]=[{"kind":"TABLE","page_number":1,"bbox":{"x":0.1,"y":0.8,"width":0.3,"height":0.1}}]
        r=reconcile_pdf(self.ocr,self.pdf,{1:self.baseline})
        self.assertIn("\n6\n",r["text_content"])
        self.assertTrue(r["hybrid_evidence"]["consensus"]["material_disagreement"])


if __name__=="__main__":
    unittest.main()
