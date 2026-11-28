import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from klone import local_lyric_lemma_study as study


class LyricLemmaStudyV151(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.manifest = self.root / "manifest.json"
        self.dictionary = self.root / "dictionary.json"
        self.write_manifest(("Kissa kissan kissaa kuusi kuusi outosana", "kissat", None))
        self.write_dictionary({"kissa":["kissa"], "kissan":["kissa"], "kissaa":["kissa"],
                               "kissat":["kissa"], "kuusi":["kuusi","kuutonen"],
                               "meri":["meri"]})

    def write_manifest(self, texts):
        self.manifest.write_text(json.dumps({"schema":"klone.lyric_import.v1",
            "releases":[{"source":"private-source","release_id":str(i),
            "title":"private-title","status":"missing" if t is None else "complete",
            "lyrics":t} for i,t in enumerate(texts)]}),encoding="utf-8")

    def write_dictionary(self, entries):
        self.dictionary.write_text(json.dumps({"schema":"klone.lyric_lemma_dictionary.v1",
                                               "entries":entries}),encoding="utf-8")

    def run_study(self, **kw):
        return study.lemma_study(self.manifest,self.dictionary,**kw)

    def test_exact_accounting(self):
        r = self.run_study(include_terms=True)
        s = r["summary"]
        self.assertEqual(s["word_count"],7)
        self.assertEqual(s["distinct_word_forms"],6)
        self.assertEqual(s["token_counts"],{"single_candidate":4,"ambiguous":2,"unmapped":1})
        self.assertEqual(s["form_counts"],{"single_candidate":4,"ambiguous":1,"unmapped":1})
        self.assertEqual(s["single_candidate_token_fraction"],4/7)
        self.assertEqual(s["matched_surface_distribution"]["word_count"],4)
        self.assertEqual(s["matched_surface_distribution"]["entropy_bits"],2)
        self.assertEqual(s["candidate_lemma_distribution"]["word_count"],4)
        self.assertEqual(s["candidate_lemma_distribution"]["entropy_bits"],0)
        self.assertEqual(s["matched_form_reduction_count"],3)
        self.assertEqual(s["matched_form_reduction_fraction"],.75)
        self.assertEqual(s["unused_dictionary_form_count"],1)
        self.assertEqual(r["candidate_lemma_examples"][0],
                         {"rank":1,"token_count":4,"text_support_count":2,"candidate_lemma":"kissa"})
        self.assertEqual(r["ambiguous_form_examples"][0]["candidate_count"],2)

    def test_missing_and_empty_dictionary(self):
        self.write_manifest((None,None))
        s = self.run_study()["summary"]
        self.assertEqual(s["word_count"],0)
        self.assertIsNone(s["single_candidate_token_fraction"])
        self.assertIsNone(s["candidate_lemma_distribution"]["entropy_bits"])
        self.write_manifest(("kissa",))
        self.write_dictionary({})
        s = self.run_study()["summary"]
        self.assertEqual(s["token_counts"]["unmapped"],1)
        self.assertEqual(s["single_candidate_token_fraction"],0)
        self.assertIsNone(s["matched_form_reduction_fraction"])

    def test_ambiguous_not_guessed(self):
        self.write_manifest(("kuusi kuusi",))
        s = self.run_study()["summary"]
        self.assertEqual(s["token_counts"]["ambiguous"],2)
        self.assertEqual(s["candidate_lemma_distribution"]["word_count"],0)
        self.assertIsNone(s["candidate_lemma_distribution"]["type_token_ratio"])

    def test_duplicates_and_records(self):
        self.write_manifest(("kissa kissan","kissa kissan","kissaa",None))
        r = self.run_study()
        self.assertEqual(r["summary"]["word_count"],3)
        self.assertEqual(r["source_inventory"]["duplicate_text_references"],1)
        self.assertEqual(len(r["records"]),2)
        self.assertEqual(sum(x["word_count"] for x in r["records"]),3)
        self.assertEqual(r["candidate_lemma_examples"][0]["text_support_count"],2)

    def test_normalization(self):
        self.write_manifest(("[Verse]\nKÄDEN, ka\u0308den!\n",))
        self.write_dictionary({"käden":["käsi"]})
        s = self.run_study()["summary"]
        self.assertEqual(s["token_counts"]["single_candidate"],2)
        self.assertEqual(s["distinct_word_forms"],1)

    def test_validation(self):
        for entries in ({"Kissa":["kissa"]},{"kissa":[]},{"kissa":["kissa","kissa"]},
                        {"kissa":["two words"]},{"kissa":"kissa"},{"kissa":[None]},
                        {"kissa!":["kissa"]},{"kissa":["x"*257]}):
            with self.subTest(entries=entries),self.assertRaises(ValueError):
                self.write_dictionary(entries)
                self.run_study()
        self.dictionary.write_text('{"schema":"klone.lyric_lemma_dictionary.v1","entries":{"a":["a"],"a":["b"]}}')
        with self.assertRaises(ValueError):
            self.run_study()

    def test_budgets(self):
        with patch.object(study,"MAX_DICTIONARY_BYTES",1),self.assertRaises(ValueError):
            self.run_study()
        with patch.object(study,"MAX_FORMS",1),self.assertRaises(ValueError):
            self.run_study()
        for kw in ({"limit":0},{"limit":True},{"include_terms":1}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):
                self.run_study(**kw)

    def test_examples(self):
        self.write_manifest(("a a b c d",))
        self.write_dictionary({"a":["x","y"],"b":["x","y"]})
        r = self.run_study(limit=1,include_terms=True)
        self.assertEqual(r["ambiguous_form_examples"][0]["normalized_word"],"a")
        self.assertEqual(r["unmapped_form_examples"][0]["normalized_word"],"c")
        self.assertEqual(r["examples_omitted"]["ambiguous"],1)
        self.assertEqual(r["examples_omitted"]["unmapped"],1)

    def test_provenance_and_privacy(self):
        before = {p:p.read_bytes() for p in (self.manifest,self.dictionary)}
        r = self.run_study()
        self.assertEqual(r,self.run_study())
        for p,key in ((self.manifest,"source_manifest_sha256"),
                      (self.dictionary,"source_dictionary_sha256")):
            self.assertEqual(r[key],hashlib.sha256(before[p]).hexdigest())
            self.assertEqual(p.read_bytes(),before[p])
        raw = json.dumps(r)
        for value in ("kissa","outosana","private-source","private-title",str(self.root)):
            self.assertNotIn(value,raw)
        self.assertIn("kissa",json.dumps(self.run_study(include_terms=True)))
        self.assertEqual(set(self.root.iterdir()),set(before))

    def test_cli(self):
        args = [sys.executable,"-m","klone.local_lyric_lemma_study",str(self.manifest),str(self.dictionary)]
        raw = subprocess.check_output(args)
        self.assertEqual(json.loads(raw),self.run_study())
        self.assertEqual(raw,subprocess.check_output(args))
        result = subprocess.run(args+["--limit","0"],capture_output=True)
        self.assertEqual(result.returncode,2)
        self.assertEqual(result.stdout,b"")
