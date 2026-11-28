import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from klone import local_lyric_morphology as study


class BackendError(Exception):
    pass


class LyricMorphologyV152(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"manifest.json"
        self.write(("Kissa kissan voi voi vieras puute", "kissat", "kissat", None))
        self.answers = {
            "kissa":[{"BASEFORM":"kissa","CLASS":"nimisana"}],
            "kissan":[{"BASEFORM":"kissa"}],
            "kissat":[{"BASEFORM":"Kissa"},{"BASEFORM":"kissa","CLASS":"nimisana"}],
            "voi":[{"BASEFORM":"voi"},{"BASEFORM":"voida"}],
            "puute":[{"BASEFORM":"puute"},{}],
        }
        self.calls = []
        self.terminated = 0

    def write(self, texts):
        self.path.write_text(json.dumps({"schema":"klone.lyric_import.v1",
            "releases":[{"source":"private-source","release_id":str(i),
            "title":"private-title","status":"missing" if t is None else "complete",
            "lyrics":t} for i,t in enumerate(texts)]}),encoding="utf-8")

    def analyze(self, word):
        self.calls.append(word)
        return self.answers.get(word,[])

    def module(self):
        parent = self
        class Engine:
            @classmethod
            def getVersion(cls):
                return "fixture-version"
            def __init__(self, language):
                if language != "fi":
                    raise AssertionError("unexpected language")
            def analyze(self, word):
                return parent.analyze(word)
            def terminate(self):
                parent.terminated += 1
        return SimpleNamespace(Voikko=Engine,VoikkoException=BackendError)

    def run_study(self, **kw):
        with patch.dict(sys.modules,{"libvoikko":self.module()}):
            return study.morphology_study(self.path,**kw)

    def test_accounting(self):
        r = self.run_study(include_terms=True)
        s = r["summary"]
        self.assertEqual(s["word_count"],7)
        self.assertEqual(s["backend_token_counts"],dict(single_candidate=3,
            ambiguous=2,no_analysis=1,incomplete_analysis=1,unsupported_length=0))
        self.assertEqual(s["token_counts"],dict(single_candidate=3,ambiguous=2,unmapped=2))
        self.assertEqual(s["matched_surface_distribution"]["distinct_word_forms"],3)
        self.assertEqual(s["candidate_lemma_distribution"]["distinct_word_forms"],1)
        self.assertEqual(s["matched_form_reduction_count"],2)
        self.assertEqual(s["analyzer_call_count"],6)
        self.assertEqual(len(set(self.calls)),len(self.calls))
        self.assertEqual(self.terminated,1)
        self.assertEqual(r["source_inventory"]["duplicate_text_references"],1)
        self.assertEqual(r["examples"]["ambiguous"][0]["candidate_lemmas"],["voi","voida"])

    def test_incomplete(self):
        for rows in ([{"BASEFORM":"kivi"},{}],[{"BASEFORM":"two words"}],
                     [{"BASEFORM":"kivi-maa"}],[{"BASEFORM":None}]):
            with self.subTest(rows=rows):
                self.assertEqual(study._candidate_result("a",lambda _:rows),
                                 ("incomplete_analysis",()))

    def test_candidate_identity(self):
        self.assertEqual(study._candidate_result("a",lambda _:[
            {"BASEFORM":"KÄSI"},{"BASEFORM":"ka\u0308si"}]),
            ("single_candidate",("käsi",)))

    def test_length(self):
        self.write(("a"*256,))
        r = self.run_study()
        self.assertEqual(r["summary"]["backend_token_counts"]["unsupported_length"],1)
        self.assertEqual(r["summary"]["analyzer_call_count"],0)
        self.assertEqual(self.calls,[])

    def test_missing_only(self):
        self.write((None,None))
        s = self.run_study()["summary"]
        self.assertEqual(s["word_count"],0)
        self.assertEqual(s["analyzer_call_count"],0)
        self.assertIsNone(s["single_candidate_token_fraction"])

    def test_privacy_replay(self):
        before = self.path.read_bytes()
        r = self.run_study()
        self.assertEqual(r,self.run_study())
        raw = json.dumps(r)
        for value in ("kissa","vieras","private-source","private-title",str(self.path)):
            self.assertNotIn(value,raw)
        self.assertEqual(self.path.read_bytes(),before)
        self.assertFalse(r["backend"]["dictionary_content_verified"])
        self.assertEqual(len(r["backend"]["candidate_snapshot_sha256"]),64)
        self.answers["kissa"] = [{"BASEFORM":"koira"}]
        self.assertNotEqual(r["backend"]["candidate_snapshot_sha256"],
                            self.run_study()["backend"]["candidate_snapshot_sha256"])

    def test_unavailable(self):
        with patch.dict(sys.modules,{"libvoikko":None}), self.assertRaisesRegex(ValueError,"unavailable"):
            study.morphology_study(self.path)

    def test_backend_failure(self):
        with patch.object(self,"analyze",side_effect=BackendError("private text")):
            with self.assertRaisesRegex(ValueError,"no fallback"):
                self.run_study()
        self.assertEqual(self.terminated,1)

    def test_limits(self):
        for kw in ({"limit":0},{"limit":True},{"include_terms":1}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):
                self.run_study(**kw)
        with patch.object(study,"MAX_FORMS",1),self.assertRaises(ValueError):
            self.run_study()
        self.assertEqual(self.terminated,1)
        with self.assertRaises(ValueError):
            study._candidate_result("a",lambda _:[{}]*101)
        with self.assertRaises(ValueError):
            study._candidate_result("a",lambda _:[None])

    def test_candidate_budget(self):
        with patch.object(study,"MAX_CANDIDATE_CHARS",1),self.assertRaisesRegex(ValueError,"candidate character budget"):
            self.run_study()
        self.assertEqual(self.terminated,1)

    def test_examples(self):
        self.write(("a a b c",))
        r = self.run_study(limit=1,include_terms=True)
        self.assertEqual(r["examples"]["no_analysis"][0]["normalized_word"],"a")
        self.assertEqual(r["examples_omitted"]["no_analysis"],2)
