import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from io import StringIO

from klone import local_lyric_research_profiles as study
from klone.local_lyric_corpus_lexicon import corpus_lexicon
from klone.local_lyric_corpus_sensitivity import sensitivity_study
from klone.local_literary_observatory import _digest


class ResearchProfilesV162(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"manifest.json"
        self.write([("complete","[Verse]\nkissa kissan"),("partial","[Verse]\nkissa kissan"),
                    ("complete","meri kissa"),("missing",None)])

    def write(self, pairs):
        self.path.write_text(json.dumps({"schema":"klone.lyric_import.v1","releases":[
            {"source":"private-source","release_id":str(i),"title":"<private-title>",
             "status":s,"lyrics":t} for i,(s,t) in enumerate(pairs)]}),encoding="utf-8")

    def build(self, **kw):
        return study.research_profiles(self.path, **kw)

    def test_release_join(self):
        r = self.build()
        self.assertEqual(len(r["profiles"]),2)
        self.assertEqual(len(r["release_index"]),4)
        a = next(x for x in r["profiles"] if len(x["release_selection_indices"])==2)
        self.assertEqual(a["release_selection_indices"],[1,2])
        self.assertEqual(a["release_status_counts"],{"complete":1,"partial":1})
        self.assertEqual(a["structure"]["section_kind_counts"],{"verse":1})
        self.assertEqual(a["lexicon"]["word_count"],2)
        self.assertIsNone(r["release_index"][-1]["record_id"])

    def test_source_equality(self):
        r = self.build()
        lex = corpus_lexicon(self.path,limit=1)
        sensitivity = sensitivity_study(self.path)
        self.assertEqual(r["source_report_digests"]["lexicon"],_digest(lex))
        self.assertEqual(r["source_report_digests"]["sensitivity"],_digest(sensitivity))
        for a,b,c in zip(r["profiles"],lex["records"],sensitivity["leave_one_out_records"]):
            self.assertEqual(a["record_id"],b["record_id"])
            self.assertEqual(a["lexicon"],{k:v for k,v in b.items() if k!="record_id"})
            self.assertEqual(a["omission_delta"],c["delta_from_all_unique"])

    def test_capture_once(self):
        with patch.object(study,"_prepare",wraps=study._prepare) as capture:
            self.build()
        self.assertEqual(capture.call_count,1)

    def test_privacy_replay(self):
        before = self.path.read_bytes()
        r = self.build()
        self.assertEqual(r,self.build())
        self.assertEqual(before,self.path.read_bytes())
        for value in ("private-source","private-title","kissan",str(self.path)):
            self.assertNotIn(value,json.dumps(r))
            self.assertNotIn(value,study.render_profiles(r))
        detailed = self.build(include_metadata=True)
        self.assertEqual(r["profiles"],detailed["profiles"])
        self.assertEqual(r["source_report_digests"],detailed["source_report_digests"])
        doc = study.render_profiles(detailed)
        self.assertIn("&lt;private-title&gt;",doc)
        self.assertNotIn("<private-title>",doc)
        self.assertIn("default-src 'none'",doc)

    def test_missing_only(self):
        self.write([("missing",None)])
        r = self.build()
        self.assertEqual(r["profiles"],[])
        self.assertEqual(len(r["release_index"]),1)
        self.assertIsNone(r["release_index"][0]["record_id"])

    def test_single_undefined(self):
        self.write([("complete","kissa")])
        x = self.build()["profiles"][0]
        self.assertIsNone(x["omission_delta"]["entropy_bits"])
        self.assertIsNone(x["lexicon"]["moving_ttr"]["mean_type_token_ratio"])
        self.assertIsNone(x["morphology"])

    def test_native(self):
        calls=[]
        class Error(Exception):
            pass
        class Engine:
            @staticmethod
            def getVersion():
                return "test-double"
            def __init__(self,language):
                calls.append(language)
            def analyze(self,word):
                calls.append(word)
                return [{"BASEFORM":"kissa" if word=="kissan" else word}]
            def terminate(self):
                calls.append("terminated")
        with patch.dict(sys.modules,{"libvoikko":SimpleNamespace(Voikko=Engine,VoikkoException=Error)}):
            r=self.build(native=True)
        self.assertEqual(calls,["fi","kissa","kissan","meri","terminated"])
        self.assertEqual(sum(x["morphology"]["backend_token_counts"]["single_candidate"]
                             for x in r["profiles"]),4)

    def test_native_opt_in(self):
        with patch.dict(sys.modules,{"libvoikko":None}):
            self.assertIsNone(self.build()["backend"])
            with self.assertRaisesRegex(ValueError,"unavailable"):
                self.build(native=True)
        for kw in ({"native":1},{"include_metadata":1}):
            with self.assertRaises(ValueError):
                self.build(**kw)

    def test_source_mismatch(self):
        original=study._structure
        def bad(*args,**kw):
            r=original(*args,**kw)
            r["records"].reverse()
            return r
        with patch.object(study,"_structure",side_effect=bad),self.assertRaisesRegex(ValueError,"identities"):
            self.build()

    def test_cli_and_budget(self):
        out=StringIO()
        with patch("sys.stdout",out):
            self.assertEqual(study.main([str(self.path)]),0)
        self.assertEqual(json.loads(out.getvalue()),self.build())
        out=StringIO()
        with patch("sys.stdout",out),patch.object(study,"MAX_OUTPUT_BYTES",1):
            with self.assertRaises(SystemExit) as e:
                study.main([str(self.path),"--html"])
        self.assertEqual(e.exception.code,2)
        self.assertEqual(out.getvalue(),"")
