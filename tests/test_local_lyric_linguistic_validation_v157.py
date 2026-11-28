import hashlib
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from klone import local_lyric_linguistic_validation as study


class LinguisticValidationV157(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"reference.json"

    def reference(self,*pairs):
        self.path.write_text(json.dumps({"schema":study.INPUT_SCHEMA,
            "cases":[{"form":w,"expected_lemma":l} for w,l in pairs]},
            ensure_ascii=False),encoding="utf-8")
        return self.path

    def evaluate(self, answers, include_terms=False):
        digest,cases = study._read_reference(self.path)
        return study._evaluate(digest,cases,
            analyze=lambda w:answers.get(w,[]),version="fixture",
            include_terms=include_terms)

    def test_all_outcomes(self):
        self.reference(("kissan","kissa"),("koiran","koira"),
            ("voi","voida"),("voi","voi"),("voi","voittaa"),
            ("outo","outo"),("puute","puute"),("a"*256,"a"))
        answers = {"kissan":[{"BASEFORM":"kissa"}],
                   "koiran":[{"BASEFORM":"kissa"}],
                   "voi":[{"BASEFORM":"voi"},{"BASEFORM":"voida"}],
                   "puute":[{"BASEFORM":"puute"},{}]}
        r = self.evaluate(answers)
        s = r["summary"]
        self.assertEqual(s["outcome_counts"],dict(zip(study.OUTCOMES,[1,1,2,1,1,1,1])))
        self.assertEqual(s["case_count"],8)
        self.assertEqual(s["distinct_form_count"],6)
        self.assertEqual(s["analyzer_call_count"],5)
        self.assertEqual(s["covered_case_count"],5)
        self.assertEqual(s["expected_lemma_hit_count"],3)
        self.assertEqual(s["candidate_coverage"],5/8)
        self.assertEqual(s["expected_lemma_hit_fraction"],3/8)
        self.assertEqual(s["hit_fraction_among_covered"],3/5)
        self.assertEqual(s["single_candidate_hit_fraction_all_cases"],1/8)
        self.assertEqual(s["single_candidate_hit_fraction_among_single"],.5)

    def test_form_reuse(self):
        self.reference(("voi","voi"),("voi","voida"))
        digest,cases = study._read_reference(self.path)
        calls=[]
        def analyze(w):
            calls.append(w)
            return [{"BASEFORM":"voi"},{"BASEFORM":"voida"}]
        r=study._evaluate(digest,cases,analyze=analyze,version="fixture",include_terms=True)
        self.assertEqual(calls,["voi"])
        self.assertEqual(r["summary"]["outcome_counts"]["ambiguous_hit"],2)
        self.assertEqual(r["records"][1]["candidate_lemmas"],["voi","voida"])

    def test_normalized_candidate_identity(self):
        self.reference(("kissan","kissa"))
        r=self.evaluate({"kissan":[{"BASEFORM":"Kissa"},{"BASEFORM":"kissa"}]})
        self.assertEqual(r["summary"]["outcome_counts"]["single_hit"],1)

    def test_undefined_denominators(self):
        self.reference(("outo","outo"))
        s=self.evaluate({})["summary"]
        self.assertEqual(s["candidate_coverage"],0)
        self.assertEqual(s["expected_lemma_hit_fraction"],0)
        self.assertIsNone(s["hit_fraction_among_covered"])
        self.assertIsNone(s["single_candidate_hit_fraction_among_single"])

    def test_reference_validation(self):
        for pairs in ((),(("voi","voi"),("voi","voi")),
                      (("Kissa","kissa"),),(("a b","a"),),
                      (("a",""),),(("a","a"*256),),(("a"*513,"a"),)):
            with self.subTest(pairs=pairs):
                self.reference(*pairs)
                with self.assertRaises(ValueError):
                    study._read_reference(self.path)
        self.path.write_text('{"schema":"klone.lyric_lemma_reference.v1","cases":[],"cases":[]}')
        with self.assertRaises(ValueError):
            study._read_reference(self.path)

    def test_privacy_and_replay(self):
        self.reference(("salainen","salaisuus"))
        before=self.path.read_bytes()
        answers={"salainen":[{"BASEFORM":"salaisuus"}]}
        r=self.evaluate(answers)
        self.assertEqual(r,self.evaluate(answers))
        self.assertEqual(before,self.path.read_bytes())
        self.assertEqual(r["source_reference_sha256"],hashlib.sha256(before).hexdigest())
        self.assertNotIn("salainen",json.dumps(r))
        self.assertNotIn("salaisuus",json.dumps(r))
        self.assertIn("salainen",json.dumps(self.evaluate(answers,True)))
        self.assertNotEqual(r["backend"]["candidate_snapshot_sha256"],
                            self.evaluate({})["backend"]["candidate_snapshot_sha256"])

    def test_budgets(self):
        self.reference(("a","a"),("a","b"))
        with patch.object(study,"MAX_BYTES",1),self.assertRaises(ValueError):
            study._read_reference(self.path)
        with patch.object(study,"MAX_CASES",1),self.assertRaises(ValueError):
            study._read_reference(self.path)
        answers={"a":[{"BASEFORM":"a"},{"BASEFORM":"b"}]}
        with patch.object(study,"MAX_CANDIDATE_CHARS",1),self.assertRaises(ValueError):
            self.evaluate(answers)
        with patch.object(study,"MAX_CANDIDATE_CHARS",5):
            self.evaluate(answers)
            with self.assertRaisesRegex(ValueError,"disclosure"):
                self.evaluate(answers,True)

    def test_public_backend(self):
        self.reference(("kissan","kissa"))
        calls=[]
        class Error(Exception):
            pass
        class Engine:
            @staticmethod
            def getVersion():
                return "fixture"
            def __init__(self,language):
                calls.append(language)
            def analyze(self,w):
                return [{"BASEFORM":"kissa"}]
            def terminate(self):
                calls.append("terminated")
        with patch.dict(sys.modules,{"libvoikko":SimpleNamespace(Voikko=Engine,VoikkoException=Error)}):
            self.assertEqual(study.validate_lemmas(self.path)["summary"]["expected_lemma_hit_count"],1)
        self.assertEqual(calls,["fi","terminated"])
        with patch.dict(sys.modules,{"libvoikko":None}),self.assertRaisesRegex(ValueError,"unavailable"):
            study.validate_lemmas(self.path)

    def test_backend_failure_cleanup(self):
        self.reference(("a","a"))
        calls=[]
        class Error(Exception):
            pass
        class Engine:
            @staticmethod
            def getVersion():
                return "fixture"
            def __init__(self,language):
                pass
            def analyze(self,w):
                raise Error("fixture")
            def terminate(self):
                calls.append("terminated")
        with patch.dict(sys.modules,{"libvoikko":SimpleNamespace(Voikko=Engine,VoikkoException=Error)}):
            with self.assertRaisesRegex(ValueError,"no fallback"):
                study.validate_lemmas(self.path)
        self.assertEqual(calls,["terminated"])

    def test_cli(self):
        self.reference(("a","a"))
        r=self.evaluate({"a":[{"BASEFORM":"a"}]})
        from io import StringIO
        out=StringIO()
        with patch.object(study,"validate_lemmas",return_value=r),patch("sys.stdout",out):
            self.assertEqual(study.main([str(self.path)]),0)
        self.assertEqual(json.loads(out.getvalue()),r)
        out=StringIO()
        with patch.object(study,"validate_lemmas",side_effect=ValueError("fixture")),patch("sys.stdout",out):
            with self.assertRaises(SystemExit) as e:
                study.main([str(self.path)])
        self.assertEqual(e.exception.code,2)
        self.assertEqual(out.getvalue(),"")
