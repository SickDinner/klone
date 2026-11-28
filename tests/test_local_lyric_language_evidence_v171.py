import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from io import StringIO

from klone import local_lyric_language_evidence as study


class LanguageEvidenceV171(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.manifest=self.root/"manifest.json"
        self.annotations=self.root/"annotations.json"
        self.lyric="maa hello\nhej мир\n\n[Chorus]\nαβ aа"
        self.write([self.lyric,self.lyric,None])
        self.rid="lyrics:"+hashlib.sha256(self.lyric.encode()).hexdigest()

    def write(self,texts):
        self.manifest.write_text(json.dumps({"schema":"klone.lyric_import.v1","releases":[
            {"source":"private-source","release_id":str(i),"title":"private-title",
             "status":"missing" if t is None else "partial","lyrics":t}
            for i,t in enumerate(texts)]}),encoding="utf-8")

    def span(self,line,first,last,label):
        return {"record_id":self.rid,"source_line":line,"first_token":first,
                "last_token":last,"language":label}

    def annotate(self,spans):
        self.annotations.write_text(json.dumps({"schema":"klone.lyric_language_annotations.v1",
            "source_manifest_sha256":hashlib.sha256(self.manifest.read_bytes()).hexdigest(),
            "spans":spans}),encoding="utf-8")

    def build(self,**kw):
        return study.language_evidence(self.manifest,**kw)

    def test_script_groups(self):
        s=self.build()["summary"]
        self.assertEqual(s["script_name_group_counts"],{
            "latin":3,"cyrillic":1,"greek":1,"mixed_name_groups":1})
        for word,expected in (("漢字","han"),("한국","hangul"),("שלום","hebrew"),
                              ("مرحبا","arabic"),("かな","hiragana"),("カナ","katakana")):
            self.assertEqual(study._script(word),expected)

    def test_no_language_inference(self):
        r=self.build()
        s=r["summary"]
        self.assertFalse(r["method"]["automatic_language_detection"])
        self.assertIsNone(r["source_annotation_sha256"])
        self.assertEqual(s["unlabeled_word_count"],6)
        self.assertEqual(s["supplied_label_counts"],{"unlabeled":6})
        for t in s["transitions"].values():
            self.assertEqual(t["unresolved"],t["pair_count"])
            self.assertIsNone(t["change_fraction_among_labeled"])

    def test_labels_and_boundaries(self):
        self.annotate([self.span(1,1,1,"fi"),self.span(1,2,2,"en"),
                       self.span(2,1,1,"sv"),self.span(2,2,2,"ru")])
        r=self.build(annotations=self.annotations)
        s=r["summary"]
        self.assertEqual(s["labeled_word_count"],4)
        self.assertEqual(s["unlabeled_word_count"],2)
        self.assertEqual(s["lines_with_multiple_supplied_labels"],2)
        self.assertEqual(s["stanza_count"],2)
        t=s["transitions"]["within_line"]
        self.assertEqual((t["pair_count"],t["changed_label"],t["unresolved"]),(3,2,1))
        self.assertEqual(t["matrix"],[{"from":"fi","to":"en","count":1},
                                       {"from":"sv","to":"ru","count":1}])
        b=s["transitions"]["adjacent_line_boundary"]
        self.assertEqual(b["matrix"],[{"from":"en","to":"sv","count":1}])
        self.assertEqual(b["pair_count"],1)
        self.assertEqual(r["source_annotation_sha256"],
                         hashlib.sha256(self.annotations.read_bytes()).hexdigest())

    def test_same_label_span(self):
        self.annotate([self.span(1,1,2,"fi")])
        t=self.build(annotations=self.annotations)["summary"]["transitions"]["within_line"]
        self.assertEqual(t["same_label"],1)
        self.assertEqual(t["changed_label"],0)
        self.assertEqual(t["change_fraction_among_labeled"],0)

    def test_invalid_spans(self):
        for spans in ([self.span(1,1,2,"fi"),self.span(1,2,2,"en")],
                      [self.span(1,1,3,"fi")],[self.span(4,1,1,"fi")],
                      [self.span(1,True,1,"fi")],[self.span(1,1,1,"und")],
                      [self.span(1,1,1,"English")]):
            self.annotate(spans)
            with self.assertRaises(ValueError):
                self.build(annotations=self.annotations)

    def test_source_binding(self):
        self.annotate([dict(self.span(1,1,1,"fi"),record_id="lyrics:"+"0"*64)])
        with self.assertRaisesRegex(ValueError,"unknown text"):
            self.build(annotations=self.annotations)
        self.annotate([])
        self.write(["another text"])
        with self.assertRaisesRegex(ValueError,"manifest mismatch"):
            self.build(annotations=self.annotations)

    def test_deduplication_and_empty(self):
        r=self.build()
        self.assertEqual(len(r["records"]),1)
        self.assertEqual(r["source_inventory"]["release_count"],3)
        self.write([None])
        s=self.build()["summary"]
        self.assertEqual(s["word_count"],0)
        self.assertIsNone(s["labeled_word_fraction"])
        self.assertEqual(s["script_name_group_counts"],{})

    def test_privacy_and_replay(self):
        self.annotate([self.span(1,1,1,"fi")])
        before=(self.manifest.read_bytes(),self.annotations.read_bytes())
        r=self.build(annotations=self.annotations)
        self.assertEqual(r,self.build(annotations=self.annotations))
        self.assertEqual(before,(self.manifest.read_bytes(),self.annotations.read_bytes()))
        for term in ("maa","hello","private-title","private-source",str(self.root)):
            self.assertNotIn(term,json.dumps(r,ensure_ascii=False))

    def test_budgets(self):
        self.annotate([self.span(1,1,1,"fi")])
        for key in ("MAX_SPANS","MAX_ANNOTATION_BYTES"):
            with patch.object(study,key,0),self.assertRaises(ValueError):
                self.build(annotations=self.annotations)

    def test_cli(self):
        out=StringIO()
        with patch("sys.stdout",out):
            self.assertEqual(study.main([str(self.manifest)]),0)
        self.assertEqual(json.loads(out.getvalue()),self.build())
        out=StringIO()
        with patch("sys.stdout",out),patch.object(study,"MAX_OUTPUT_BYTES",1):
            with self.assertRaises(SystemExit) as exc:
                study.main([str(self.manifest)])
        self.assertEqual(exc.exception.code,2)
        self.assertEqual(out.getvalue(),"")
