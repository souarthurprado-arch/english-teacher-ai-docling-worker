import unittest
from unittest.mock import patch

from docling_v2_pilot import endpoint, request_body, inspect_result, valid_bbox
from docling_actions_worker import batch_page_map, normalize_bbox, extract_batch, compact_document, source_text_fragment, safe_failure_message

def fixture():
    return {"status":"success","errors":[],"document":{"json_content":{
        "version":"synthetic","pages":{"1":{"size":{"width":200,"height":100}}},
        "texts":[{"text":"Synthetic exercise","prov":[{"page_no":1,"bbox":{"l":10,"t":20,"r":90,"b":40,"coord_origin":"TOPLEFT"}}]}],
        "pictures":[],"tables":[]}}}

class PilotTests(unittest.TestCase):
    def test_explicit_presets(self):
        for profile,preset in [("500m","granite_docling_v2_500m"),("2b","granite_docling_v2_2b")]:
            body=request_body(b"synthetic",profile)
            self.assertEqual(body["options"]["pipeline"],"vlm")
            self.assertEqual(body["options"]["vlm_pipeline_preset"],preset)
            self.assertIn("doclang",body["options"]["to_formats"])
        self.assertEqual(request_body(b"synthetic","standard")["options"]["pipeline"],"standard")

    def test_canonical_v1_source_and_target(self):
        body=request_body(b"synthetic","standard")
        self.assertEqual(body["sources"],[{"kind":"file","filename":"page.pdf","base64_string":"c3ludGhldGlj"}])
        self.assertEqual(body["target"],{"kind":"inbody"})
        self.assertNotIn("file_sources",body)
        with patch("docling_actions_worker.http_json",return_value=fixture()) as send, patch("docling_actions_worker.compact_document",return_value={"ok":True}):
            self.assertEqual(extract_batch("https://example.invalid/synthetic.pdf",(1,1),1),{"ok":True})
            request=send.call_args.kwargs["body"]
            self.assertEqual(request["sources"],[{"kind":"http","url":"https://example.invalid/synthetic.pdf"}])
            self.assertEqual(request["target"],{"kind":"inbody"})
            self.assertNotIn("http_sources",request)
            self.assertEqual(request["options"]["page_range"],[1,1])

    def test_source_marker_preserved_without_invention(self):
        for marker, value, original in [
            ("C.", "playing", "C. playing"),
            ("(b)", "go", "(b) go"),
            ("2)", "writes", "2)writes"),
            ("A.", "A. play", "A. play"),
        ]:
            raw = {"label":"list_item","text":value,"orig":original,"marker":marker,"enumerated":True}
            self.assertEqual(source_text_fragment(raw),original)
        # Ordinary words and automatically generated bullets stay unmodified.
        self.assertEqual(source_text_fragment({"label":"text","text":"play","orig":"PLAY"}),"play")
        self.assertEqual(source_text_fragment({"label":"list_item","text":"play","orig":"play","marker":"-","enumerated":False}),"play")
        for raw in [
            {"label":"list_item","text":"play","orig":"play","marker":"A.","enumerated":True},
            {"label":"list_item","text":"play","orig":"B. play","marker":"A.","enumerated":True},
            {"label":"list_item","text":"play","orig":"A. plays","marker":"A.","enumerated":True},
        ]:
            with self.assertRaises(RuntimeError):
                source_text_fragment(raw)

    def test_compact_evidence_retains_source_marker_in_both_modes(self):
        document=fixture()["document"]["json_content"]
        document["texts"][0].update(label="list_item",text="playing",orig="C. playing",marker="C.",enumerated=True)
        for reconstruct in [False,True]:
            evidence=compact_document(document,"",page_range=(1,1),total_pages=1,preserve_text_geometry=reconstruct)
            self.assertEqual(evidence["text_content"],"[[PAGE 1]]\nC. playing")
            if reconstruct:
                self.assertEqual(evidence["elements"][0]["text"],"C. playing")
        document["texts"][0]["orig"]="playing"
        with self.assertRaises(RuntimeError):
            compact_document(document,"",page_range=(1,1),total_pages=1)

    def test_public_failure_diagnostics_do_not_leak_source(self):
        from urllib.error import HTTPError
        private="https://example.invalid/source.pdf?token=synthetic-secret"
        for exc in [RuntimeError(private), ValueError("Synthetic confidential file.pdf"), HTTPError(private,403,"private",{},None)]:
            message=safe_failure_message(exc)
            self.assertNotIn("example.invalid",message)
            self.assertNotIn("synthetic-secret",message)
            self.assertNotIn("confidential",message)
        reason="Uncorroborated source list marker; evidence requires recovery."
        self.assertEqual(safe_failure_message(RuntimeError(reason)),reason)

    def test_loopback_only(self):
        self.assertEqual(endpoint("http://127.0.0.1:5001"),"http://127.0.0.1:5001/v1/convert/source")
        for value in ["https://example.com","http://127.0.0.1.example.com:5001","http://user@127.0.0.1","http://127.0.0.1/other","http://127.0.0.1?x=1"]:
            with self.assertRaises(ValueError):
                endpoint(value)

    def test_valid_and_partial(self):
        self.assertEqual(inspect_result(fixture())["counts"]["texts"],1)
        result=fixture();result["status"]="partial_success"
        with self.assertRaises(ValueError):
            inspect_result(result)

    def test_page_provenance_and_geometry(self):
        for mutate in [lambda d:d["texts"][0]["prov"][0].update(page_no=2),
                       lambda d:d["texts"][0]["prov"][0]["bbox"].update(r=300),
                       lambda d:d["texts"][0]["prov"][0]["bbox"].update(coord_origin="UNKNOWN"),
                       lambda d:d["pages"].update({"2":{}})]:
            result=fixture()
            mutate(result["document"]["json_content"])
            with self.assertRaises(ValueError):
                inspect_result(result)

    def test_batch_page_mapping(self):
        self.assertEqual(batch_page_map({"pages":{"2":{},"3":{}}},(2,3)),{2:2,3:3})
        self.assertEqual(batch_page_map({"pages":{"1":{},"2":{}}},(2,3)),{1:2,2:3})
        with self.assertRaises(RuntimeError):
            batch_page_map({"pages":{"2":{}}},(2,3))

    def test_worker_crop_geometry(self):
        b={"l":10,"r":90,"t":20,"b":40,"coord_origin":"TOPLEFT"}
        self.assertEqual(normalize_bbox(b,(200,100))["coordinate_space"],"RELATIVE_TOP_LEFT")
        self.assertIsNone(normalize_bbox({**b,"r":300},(200,100)))
        self.assertIsNone(normalize_bbox({**b,"coord_origin":"UNKNOWN"},(200,100)))

if __name__=="__main__":
    unittest.main()
