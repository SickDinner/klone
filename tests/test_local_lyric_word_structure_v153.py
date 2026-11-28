import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from klone import local_lyric_word_structure as study
from klone.local_lyric_archive_import import _prepare


class WordStructureV153(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"manifest.json"
        self.write(("kehitys ylitys tilitys maailman", "kehitys kissan kissat", None))
        def noun(base, case="nimento", number="singular"):
            return dict(CLASS="nimisana",SIJAMUOTO=case,NUMBER=number,WORDBASES=base)
        self.answers = {
            "kehitys":[noun("+kehit(kehittää)+ys(+ys)")],
            "ylitys":[noun("+ylit(ylittää)+ys(+ys)")],
            "tilitys":[noun("+tilit(tilittää)+ys(+ys)"),noun("+tilitys(tilitys)")],
            "maailman":[noun("+maa(maa)+ilma(ilma)","omanto"),noun("+maailma(maailma)","omanto")],
            "kissan":[noun("+kissa(kissa)","omanto")],
            "kissat":[noun("+kissa(kissa)",number="plural")],
        }
        self.calls = []

    def write(self,texts):
        self.path.write_text(json.dumps({"schema":"klone.lyric_import.v1","releases":[
            {"source":"private-source","title":"private-title","release_id":str(i),
             "status":"missing" if t is None else "complete","lyrics":t}
            for i,t in enumerate(texts)]}),encoding="utf-8")

    def analyze(self,word):
        self.calls.append(word)
        return self.answers.get(word,[])

    def run_study(self,**kw):
        return study._from_prepared(*_prepare(self.path),analyze=self.analyze,
            version="test-double",limit=kw.get("limit",20),include_terms=kw.get("include_terms",False))

    def test_independent_consensus(self):
        r = self.run_study()
        s = r["summary"]
        self.assertEqual(s["word_count"],7)
        self.assertEqual(s["analyzer_call_count"],6)
        self.assertEqual(len(set(self.calls)),6)
        self.assertEqual(s["features"]["CLASS"]["token_counts"]["consensus"],7)
        self.assertEqual(s["features"]["WORDBASES"]["token_counts"]["ambiguous"],2)
        self.assertEqual(s["features"]["WORDBASES"]["token_counts"]["consensus"],5)
        self.assertEqual(s["features"]["MOOD"]["token_counts"]["missing"],7)

    def test_annotation_groups(self):
        r = self.run_study(include_terms=True)
        groups = r["annotation_groups"]
        affix = groups["annotated_affixes"]["examples"][0]
        self.assertEqual(affix["annotation"],"+ys")
        self.assertEqual(affix["distinct_form_count"],2)
        self.assertEqual(affix["token_count"],3)
        self.assertEqual(affix["form_examples"],["kehitys","ylitys"])
        base = groups["annotated_bases"]["examples"][0]
        self.assertEqual(base["annotation"],"kissa")
        self.assertEqual(base["form_examples"],["kissan","kissat"])
        self.assertEqual(groups["annotated_bases"]["distinct_annotation_count"],3)

    def test_parse_subset(self):
        self.assertEqual(study._segments("+yli+luonno(luonto)+lli+nen(+nen)"),
            (("yli",None),("luonno","luonto"),("lli",None),("nen","+nen")))
        for value in ("", "junk", "+a(b)junk", "+a()", "+a(b(c))"):
            with self.subTest(value=value):
                self.assertIsNone(study._segments(value))

    def test_feature_states(self):
        f = study._feature
        self.assertEqual(f([],"CLASS"),("no_analysis",()))
        self.assertEqual(f([{}],"CLASS"),("missing",()))
        self.assertEqual(f([{"CLASS":"nimisana"},{}],"CLASS"),("incomplete",()))
        self.assertEqual(f([{"CLASS":"nimisana"},{"CLASS":"teonsana"}],"CLASS"),
                         ("ambiguous",("nimisana","teonsana")))
        self.assertEqual(f([{"WORDBASES":"+a(b)?"}],"WORDBASES"),("unsupported",()))
        self.assertEqual(f([{"CLASS":42}],"CLASS"),("unsupported",()))

    def test_duplicate_annotations(self):
        self.write(("sana sana",))
        self.answers["sana"]=[{"WORDBASES":"+sana(sana)+sana(sana)"}]
        e = self.run_study(include_terms=True)["annotation_groups"]["annotated_bases"]["examples"][0]
        self.assertEqual(e["token_count"],2)
        self.assertEqual(e["distinct_form_count"],1)

    def test_missing_and_length(self):
        self.write((None,None))
        self.assertEqual(self.run_study()["summary"]["word_count"],0)
        self.write(("a"*256,))
        s = self.run_study()["summary"]
        self.assertEqual(s["analyzer_call_count"],0)
        self.assertEqual(s["features"]["CLASS"]["token_counts"]["unsupported_length"],1)
        self.assertEqual(self.calls,[])

    def test_record_accounting(self):
        self.write(("kehitys ylitys","kehitys ylitys","maailman",None))
        r = self.run_study()
        self.assertEqual(r["source_inventory"]["duplicate_text_references"],1)
        self.assertEqual(len(r["records"]),2)
        for field in study.FEATURES:
            for state,n in r["summary"]["features"][field]["token_counts"].items():
                self.assertEqual(sum(x["features"][field]["token_counts"][state] for x in r["records"]),n)

    def test_privacy_replay(self):
        raw = self.path.read_bytes()
        r = self.run_study()
        self.assertEqual(r,self.run_study())
        serialized = json.dumps(r)
        for v in ("kehittää","kissan","private-source","private-title",str(self.path)):
            self.assertNotIn(v,serialized)
        self.assertEqual(raw,self.path.read_bytes())
        self.assertIn("kehittää",json.dumps(self.run_study(include_terms=True),ensure_ascii=False))
        self.answers["kehitys"]=[{"CLASS":"teonsana"}]
        self.assertNotEqual(r["backend"]["feature_snapshot_sha256"],
                            self.run_study()["backend"]["feature_snapshot_sha256"])

    def test_budgets(self):
        with patch.object(study,"MAX_TOTAL_CHARS",1),self.assertRaises(ValueError):
            self.run_study()
        with patch.object(study,"MAX_FORMS",1),self.assertRaises(ValueError):
            self.run_study()
        with self.assertRaises(ValueError):
            study._capture_features("a",lambda w:[{}]*101)
        r = self.run_study(limit=1,include_terms=True)
        self.assertEqual(r["annotation_groups"]["annotated_bases"]["examples_omitted"],2)
        self.assertEqual(r["annotation_groups"]["annotated_bases"]["examples"][0]["form_examples_omitted"],1)

    def test_public_backend(self):
        calls = self.calls
        analyze = self.analyze
        class Error(Exception):
            pass
        class Engine:
            @staticmethod
            def getVersion():
                return "test-double"
            def __init__(self,language):
                if language!="fi":
                    raise AssertionError(language)
            def analyze(self,w):
                return analyze(w)
            def terminate(self):
                calls.append("terminated")
        with patch.dict(sys.modules,{"libvoikko":SimpleNamespace(Voikko=Engine,VoikkoException=Error)}):
            self.assertEqual(study.word_structure_study(self.path)["summary"]["word_count"],7)
        self.assertEqual(calls[-1],"terminated")
        with patch.dict(sys.modules,{"libvoikko":None}),self.assertRaisesRegex(ValueError,"unavailable"):
            study.word_structure_study(self.path)
        with self.assertRaises(ValueError):
            study.word_structure_study(self.path,limit=True)
