import unittest
import fitz
from visual_materializer import normalized_clip, render_png

class VisualCropTests(unittest.TestCase):
    def setUp(self):
        self.doc=fitz.open()
        self.page=self.doc.new_page(width=200,height=100)
        self.page.draw_rect(fitz.Rect(20,20,70,80),color=(1,0,0),fill=(1,0,0))
        self.page.draw_rect(fitz.Rect(110,20,160,80),color=(0,0,1),fill=(0,0,1))
        self.box={"x":0.1,"y":0.2,"width":0.25,"height":0.6,"coordinate_space":"RELATIVE_TOP_LEFT"}
    def tearDown(self):
        self.doc.close()
    def test_exact_region(self):
        clip=normalized_clip(self.page,self.box)
        self.assertAlmostEqual(clip.x0,20)
        self.assertAlmostEqual(clip.x1,70)
        png,w,h=render_png(self.page,self.box)
        pix=fitz.Pixmap(png)
        self.assertEqual((pix.width,pix.height),(w,h))
        self.assertEqual(pix.pixel(w//2,h//2),(255,0,0))
    def test_invalid_geometry(self):
        for change in ({"x":-0.1},{"width":1},{"coordinate_space":"ABSOLUTE"},{"height":float("nan")},{"x":"0.1"}):
            with self.assertRaises(RuntimeError):
                normalized_clip(self.page,{**self.box,**change})
    def test_rotation_requires_review(self):
        self.page.set_rotation(90)
        with self.assertRaises(RuntimeError):
            normalized_clip(self.page,self.box)

if __name__=="__main__":
    unittest.main()
