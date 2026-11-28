import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from io import StringIO
import sys
from types import SimpleNamespace

from klone import local_lyric_evidence_review as study


class EvidenceReviewV167(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"manifest.json"
        self.write(["maa\nkissa","maa\nkissa\nkoira",
                    "z z z z","a b c d e","rakkautta\nmeri",None])

    def write(self,texts):
        self.path.write_text(json.dumps({"schema":"klone.lyric_import.v1","releases":[
            {"source":"private-source","release_id":str(i),"title":"private-title",
             "status":"missing" if t is None else "partial","lyrics":t}
            for i,t in enumerate(texts)]}),encoding="utf-8")

    def build(self,**kw):
        return study.evidence_review(self.path,**kw)

    def test_omissions(self):
        x=study._omissions([(1,2),(2,4),(3,6),(4,8)])
        self.assertEqual(x["defined_count"],4)
        self.assertEqual(x["undefined_count"],0)
        self.assertAlmostEqual(x["minimum"],1)
        self.assertAlmostEqual(x["maximum"],1)
        self.assertEqual(x["direction_counts"]["positive"],4)

    def test_undefined(self):
        self.assertIsNone(study._correlation([(1,1),(2,2)]))
        self.assertIsNone(study._correlation([(1,1),(1,2),(1,3)]))
        self.assertEqual(study._omissions([(1,2),(2,4),(3,6)])["undefined_count"],3)

    def test_pairwise(self):
        rows=[[{"x":1,"y":2},{"x":100,"y":None},{"x":None,"y":100}],
              [{"x":3,"y":6},{"x":5,"y":10}]]
        p,n=study._pairs(rows,"x","y")
        self.assertEqual(p,[(1,2),(4,8)])
        self.assertEqual(n,3)

    def test_assessment(self):
        o={"defined_count":20,"undefined_count":0,"direction_counts":{"positive":20}}
        self.assertEqual(study._assessment(None,.4,o,20),"insufficient_defined_evidence")
        self.assertEqual(study._assessment(.4,.4,o,19),"limited_support")
        self.assertEqual(study._assessment(-.4,.4,o,20),"direction_sensitive")
        self.assertEqual(study._assessment(.7,.4,o,20),"weighting_sensitive")
        self.assertEqual(study._assessment(.15,.1,o,20),"small_descriptive_association")
        self.assertEqual(study._assessment(.4,.41,o,20),"direction_consistent_in_tested_scenarios")

    def test_real_join(self):
        r=self.build()
        self.assertEqual(r["summary"]["unique_text_count"],5)
        self.assertEqual(r["summary"]["group_count"],4)
        self.assertEqual(r["summary"]["correlation_count"],45)
        self.assertEqual(sum(r["summary"]["assessment_counts"].values()),45)
        self.assertEqual(r["summary"]["omission_experiment_count"],
                         sum(x["group_support_count"] for x in r["correlations"]))
        self.assertEqual(r["summary"]["omission_pair_visits"],
                         sum(x["group_support_count"]*(x["group_support_count"]-1)
                             for x in r["correlations"]))
        self.assertEqual(r["rhythm_sensitivity"]["estimated_syllables"]["delta"],1)
        self.assertEqual(set(r["source_report_digests"]),{"style","rhythm"})

    def test_empty_and_single(self):
        for texts in ([None],["maa","maa",None]):
            self.write(texts)
            r=self.build()
            self.assertEqual(r["summary"]["assessment_counts"],
                             {"insufficient_defined_evidence":45})

    def test_source_and_arithmetic_mismatch(self):
        original=study._style
        def wrong_source(*args,**kw):
            r=original(*args,**kw)
            r["source_manifest_sha256"]="wrong"
            return r
        def wrong_arithmetic(*args,**kw):
            r=original(*args,**kw)
            r["scenarios"]["equal_text"]["correlations"][0]["pearson_r"]=123
            return r
        for f,message in ((wrong_source,"source"),(wrong_arithmetic,"correlation mismatch")):
            with patch.object(study,"_style",f),self.assertRaisesRegex(ValueError,message):
                self.build()

    def test_native_opt_in(self):
        self.write(["kissa kissan"])
        calls=[]
        class Error(Exception):
            pass
        class Engine:
            @staticmethod
            def getVersion():
                return "test-double"
            def __init__(self,language):
                calls.append(language)
            def analyze(self,w):
                calls.append(w)
                return [{"BASEFORM":"kissa"}]
            def terminate(self):
                calls.append("terminated")
        with patch.dict(sys.modules,{"libvoikko":SimpleNamespace(Voikko=Engine,VoikkoException=Error)}):
            self.assertFalse(self.build()["method"]["native"])
            self.assertEqual(calls,[])
            self.assertTrue(self.build(native=True)["method"]["native"])
        self.assertEqual(calls,["fi","kissa","kissan","terminated"])

    def test_privacy_replay_capture(self):
        self.write(["salainen sana"])
        before=self.path.read_bytes()
        with patch.object(study,"_prepare",wraps=study._prepare) as capture:
            r=self.build()
        self.assertEqual(capture.call_count,1)
        self.assertEqual(r,self.build())
        self.assertEqual(before,self.path.read_bytes())
        for term in ("salainen","private-source","private-title",str(self.path)):
            self.assertNotIn(term,json.dumps(r))

    def test_budgets_and_cli(self):
        with patch.object(study,"MAX_OMISSION_VISITS",1),self.assertRaises(ValueError):
            self.build()
        with self.assertRaises(ValueError):
            self.build(native=1)
        self.write(["maa"])
        out=StringIO()
        with patch("sys.stdout",out):
            self.assertEqual(study.main([str(self.path)]),0)
        self.assertEqual(json.loads(out.getvalue()),self.build())
        out=StringIO()
        with patch("sys.stdout",out),patch.object(study,"MAX_OUTPUT_BYTES",1):
            with self.assertRaises(SystemExit) as e:
                study.main([str(self.path)])
        self.assertEqual(e.exception.code,2)
        self.assertEqual(out.getvalue(),"")
