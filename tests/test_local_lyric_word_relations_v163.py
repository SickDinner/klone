import json
from pathlib import Path
import tempfile
import unittest
from io import StringIO
import sys
from types import SimpleNamespace
from unittest.mock import patch

from klone import local_lyric_word_relations as study
from klone.local_lyric_archive_import import _prepare


class WordRelationsV163(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/"manifest.json"
        self.write(["kissa kissan kissa\nkehitys ylitys\n\nmeri\n[Chorus]\nmeri",None])

    def write(self,texts):
        self.path.write_text(json.dumps({"schema":"klone.lyric_import.v1","releases":[
            {"source":"private-source","release_id":str(i),"title":"private-title",
             "status":"missing" if t is None else "complete","lyrics":t}
            for i,t in enumerate(texts)]}),encoding="utf-8")

    def build(self,**kw):
        return study.relation_study(self.path,**kw)

    @staticmethod
    def analyze(w):
        base={"kissan":"kissa"}.get(w,w)
        annotation={"kehitys":"+kehit(kehittää)+ys(+ys)",
                    "ylitys":"+ylit(ylittää)+ys(+ys)"}.get(w,"+"+base+"("+base+")")
        return [{"BASEFORM":base,"WORDBASES":annotation}]

    def native(self,**kw):
        return study._from_prepared(*_prepare(self.path),analyze=self.analyze,
                                    version="test-double",**kw)

    def test_scope(self):
        r=self.build(window=1)
        self.assertEqual(r["summary"]["word_count"],7)
        self.assertEqual(r["summary"]["pair_visits"],4)
        self.assertEqual(r["summary"]["scopes"]["within_line"]["pair_count"],3)
        self.assertEqual(r["summary"]["scopes"]["line_end"]["pair_count"],1)
        self.assertEqual(r["summary"]["scopes"]["within_line"]["lemma"]["not_requested"],3)

    def test_identical(self):
        s=self.build(window=2)["summary"]["scopes"]["within_line"]
        self.assertEqual(s["pair_count"],4)
        self.assertEqual(s["excluded_identical"],1)
        self.assertEqual(s["distinct_form_pair_count"],3)

    def test_independent_channels(self):
        r=self.native(window=1,include_terms=True)
        s=r["summary"]["scopes"]["within_line"]
        self.assertEqual(s["lemma"]["shared"],2)
        self.assertEqual(s["annotated_base"]["shared"],2)
        self.assertEqual(s["annotated_affix"]["shared"],1)
        self.assertEqual(s["annotated_base"]["distinct"],1)
        row=next(x for x in r["examples"]["within_line"] if x["normalized_words"]==["kehitys","ylitys"])
        self.assertEqual(row["states"]["lemma"],"distinct")
        self.assertEqual(row["states"]["annotated_affix"],"shared")
        self.assertIn(row["states"]["written_rhyme"],study.RHYME[3:])

    def test_ambiguity(self):
        result=study._native("voi",lambda w:[
            {"BASEFORM":"voi","WORDBASES":"+voi(voi)"},
            {"BASEFORM":"voida","WORDBASES":"+voi(voi)"}])
        self.assertIsNone(result[0])
        self.assertEqual(result[1],frozenset({"voi"}))
        self.assertEqual(result[2],frozenset())
        self.assertEqual(study._relation(None,result[1],True),"unresolved")
        self.assertEqual(study._native("puute",lambda w:[{}]),(None,None,None))

    def test_duplicate_and_empty(self):
        self.write(["kissa kissan","kissa kissan",None])
        r=self.native()
        self.assertEqual(r["summary"]["unique_text_count"],1)
        self.assertEqual(r["summary"]["analyzer_call_count"],2)
        self.assertEqual(r["summary"]["pair_visits"],1)
        self.write([None])
        r=self.build()
        self.assertEqual(r["records"],[])
        self.assertEqual(r["summary"]["pair_visits"],0)

    def test_record_accounting(self):
        self.write(["kissa kissan\nmeri", "kehitys ylitys",None])
        r=self.native()
        for scope in study.SCOPES:
            s=r["summary"]["scopes"][scope]
            for c in study.CHANNELS:
                for k,v in s[c].items():
                    self.assertEqual(v,sum(x["scopes"][scope][c][k] for x in r["records"]))
            self.assertEqual(sum(x["pair_count"] for x in s["joint_counts"]),s["distinct_form_pair_count"])

    def test_privacy_replay(self):
        before=self.path.read_bytes()
        r=self.native()
        self.assertEqual(r,self.native())
        self.assertEqual(before,self.path.read_bytes())
        for value in ("kissan","kehitys","private-title","private-source",str(self.path)):
            self.assertNotIn(value,json.dumps(r))
        disclosed=self.native(include_terms=True)
        self.assertEqual(disclosed["summary"],r["summary"])
        self.assertEqual(disclosed["backend"],r["backend"])
        self.assertEqual(disclosed["records"],r["records"])
        self.assertIn("kissan",json.dumps(disclosed))

    def test_example_cap(self):
        r=self.native(window=1,limit=1)
        self.assertEqual(len(r["examples"]["within_line"]),1)
        self.assertEqual(r["examples_omitted"]["within_line"],2)

    def test_public_native(self):
        calls=[]
        outer=self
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
                return outer.analyze(w)
            def terminate(self):
                calls.append("terminated")
        with patch.dict(sys.modules,{"libvoikko":SimpleNamespace(Voikko=Engine,VoikkoException=Error)}):
            r=self.build(native=True)
        self.assertEqual(calls,["fi","kehitys","kissa","kissan","meri","ylitys","terminated"])
        self.assertEqual(r["summary"]["analyzer_call_count"],5)
        with patch.dict(sys.modules,{"libvoikko":None}):
            self.assertIsNone(self.build()["backend"])
            with self.assertRaisesRegex(ValueError,"unavailable"):
                self.build(native=True)

    def test_budgets_and_cli(self):
        for key in ("MAX_PAIR_VISITS","MAX_FORMS","MAX_ANNOTATION_CHARS"):
            with patch.object(study,key,1),self.assertRaises(ValueError):
                self.native()
        for kw in ({"window":0},{"limit":True},{"native":1},{"include_terms":1}):
            with self.assertRaises(ValueError):
                self.build(**kw)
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
