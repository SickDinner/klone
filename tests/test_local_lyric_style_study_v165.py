import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from io import StringIO
import sys
from types import SimpleNamespace

from klone import local_lyric_style_study as study


class StyleStudyV165(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"manifest.json"
        self.write(["a\nb","a\nb\nc\nc","z z z z z z",None])

    def write(self,texts):
        self.path.write_text(json.dumps({"schema":"klone.lyric_import.v1","releases":[
            {"source":"private-source","release_id":str(i),"title":"private-title",
             "status":"missing" if t is None else "partial","lyrics":t}
            for i,t in enumerate(texts)]}),encoding="utf-8")

    def build(self,**kw):
        return study.style_study(self.path,**kw)

    def test_group_weighting(self):
        r=self.build()
        self.assertEqual(r["summary"],{"unique_text_count":3,"word_count":12,
            "candidate_component_count":1,"singleton_count":1,"group_count":2})
        a=r["scenarios"]["equal_text"]["distributions"]["word_count"]
        b=r["scenarios"]["equal_candidate_group"]["distributions"]["word_count"]
        self.assertEqual(a["mean"],4)
        self.assertEqual(b["mean"],4.5)
        self.assertEqual(r["group_minus_text_mean_delta"]["word_count"],.5)
        self.assertEqual(sorted(g["text_count"] for g in r["groups"]),[1,2])

    def test_distribution(self):
        self.assertEqual(study._distribution([1,2,3,4],5),
            {"defined_count":4,"undefined_count":1,"mean":2.5,"minimum":1,
             "q1":1.75,"median":2.5,"q3":3.25,"maximum":4})
        self.assertIsNone(study._distribution([],3)["mean"])
        self.assertEqual(study._distribution([7],3)["q3"],7)

    def test_pearson(self):
        for pairs,value in (([(1,2),(2,4),(3,6)],1),
                            ([(1,6),(2,4),(3,2)],-1)):
            self.assertAlmostEqual(study._pearson(pairs)["pearson_r"],value)
        self.assertEqual(study._pearson([(1,2),(2,4)])["status"],"insufficient_units")
        self.assertEqual(study._pearson([(1,2),(1,4),(1,6)])["status"],"constant_metric")

    def test_pairwise_group_members(self):
        a,b=study.METRICS[:2]
        def row(x,y):
            return {**dict.fromkeys(study.METRICS),a:x,b:y}
        groups=[[row(1,2),row(100,None),row(None,500)],
                [row(2,4)],[row(3,6)]]
        r=study._compare(groups)
        c=r["correlations"][0]
        self.assertEqual(c["metrics"],[a,b])
        self.assertEqual(c["contributing_text_count"],3)
        self.assertEqual(c["defined_unit_count"],3)
        self.assertAlmostEqual(c["pearson_r"],1)
        self.assertNotEqual(r["distributions"][a]["mean"],2)

    def test_rhyme_denominator(self):
        scope={"written_rhyme":dict(zip(study.RHYME,[10,8,6,2,1,1]))}
        self.assertEqual(study._rhyme(scope),.4)
        scope={"written_rhyme":dict.fromkeys(study.RHYME,0)}
        self.assertIsNone(study._rhyme(scope))

    def test_empty_single_duplicate(self):
        for texts,n in (([None],0),(["kissa","kissa",None],1)):
            self.write(texts)
            r=self.build()
            self.assertEqual(r["summary"]["unique_text_count"],n)
            self.assertEqual(r["summary"]["group_count"],n)
            for s in r["scenarios"].values():
                self.assertEqual(len(s["correlations"]),45)
                self.assertTrue(all(c["pearson_r"] is None for c in s["correlations"]))

    def test_capture_and_source_mismatch(self):
        with patch.object(study,"_prepare",wraps=study._prepare) as capture:
            self.build()
        self.assertEqual(capture.call_count,1)
        original=study._versions
        def bad(*args,**kw):
            r=original(*args,**kw)
            r["source_manifest_sha256"]="wrong"
            return r
        with patch.object(study,"_versions",bad),self.assertRaisesRegex(ValueError,"source evidence"):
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
            base=self.build()
            self.assertEqual(calls,[])
            r=self.build(native=True)
        self.assertEqual(calls,["fi","kissa","kissan","terminated"])
        self.assertIsNone(base["records"][0]["metrics"]["single_lemma_candidate_fraction"])
        self.assertEqual(r["records"][0]["metrics"]["single_lemma_candidate_fraction"],1)
        with patch.dict(sys.modules,{"libvoikko":None}),self.assertRaisesRegex(ValueError,"unavailable"):
            self.build(native=True)

    def test_privacy_replay(self):
        self.write(["salainen sana","SALAINEN SANA!"])
        before=self.path.read_bytes()
        r=self.build()
        self.assertEqual(r,self.build())
        self.assertEqual(before,self.path.read_bytes())
        for term in ("salainen","private-source","private-title",str(self.path)):
            self.assertNotIn(term,json.dumps(r))
        self.assertEqual(set(r["source_report_digests"]),{"profiles","written_relations","versions"})

    def test_cli_and_budget(self):
        with self.assertRaises(ValueError):
            self.build(native=1)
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
