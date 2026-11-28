import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from klone import local_lyric_cooccurrence as study


class CooccurrenceV155(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"manifest.json"

    def manifest(self,*texts):
        self.path.write_text(json.dumps({"schema":"klone.lyric_import.v1","releases":[
            {"source":"fixture","release_id":str(i),"title":"private-title",
             "status":"missing" if t is None else "complete","lyrics":t}
            for i,t in enumerate(texts)]}),encoding="utf-8")
        return self.path

    def test_exact_accounting(self):
        p = self.manifest("a b a c\nb c","b a","b a",None)
        r = study.cooccurrence_study(p,window=2,min_count=1,include_words=True)
        s = r["summary"]
        self.assertEqual(s["word_count"],8)
        self.assertEqual(s["unique_text_count"],2)
        self.assertEqual(s["position_pair_visits"],7)
        self.assertEqual(s["excluded_same_form_pairs"],1)
        self.assertEqual(s["distinct_form_pair_occurrences"],6)
        self.assertEqual(s["distinct_pair_types"],3)
        self.assertEqual(s["cross_text_pair_type_count"],1)
        self.assertEqual(s["endpoint_total"],12)
        self.assertEqual(s["distance_histogram"],{"1":5,"2":1})
        self.assertEqual(r["source_inventory"]["duplicate_text_references"],1)
        pairs = {tuple(e["normalized_words"]):e for e in r["frequency_examples"]}
        self.assertEqual(pairs["a","b"]["pair_occurrences"],3)
        self.assertEqual(pairs["a","b"]["text_support_count"],2)
        self.assertEqual(pairs["b","c"]["mean_position_distance"],1.5)
        self.assertAlmostEqual(pairs["a","b"]["pmi_bits"],math.log2(36/20))
        self.assertAlmostEqual(pairs["a","c"]["pmi_bits"],0)
        self.assertAlmostEqual(pairs["b","c"]["pmi_bits"],math.log2(24/15))

    def test_boundary_and_normalization(self):
        r = study.cooccurrence_study(self.manifest("[Verse 2]\nKÄSI, käsi meri\ntuuli yö"),
                                     window=3,min_count=1,include_words=True)
        pairs = {tuple(e["normalized_words"]) for e in r["frequency_examples"]}
        self.assertEqual(pairs,{("käsi","meri"),("tuuli","yö")})
        self.assertEqual(r["summary"]["excluded_same_form_pairs"],1)
        self.assertEqual(r["summary"]["word_count"],5)

    def test_window(self):
        p = self.manifest("a b c d")
        for w,n in ((1,3),(2,5),(3,6),(5,6)):
            with self.subTest(window=w):
                s = study.cooccurrence_study(p,window=w)["summary"]
                self.assertEqual(s["position_pair_visits"],n)

    def test_threshold_not_marginals(self):
        p = self.manifest("a b a c")
        r = study.cooccurrence_study(p,window=2,min_count=1,include_words=True)
        q = study.cooccurrence_study(p,window=2,min_count=2,include_words=True)
        self.assertEqual(q["frequency_examples"],r["frequency_examples"][:1])
        self.assertEqual(q["summary"]["below_minimum_pair_types"],2)
        self.assertEqual(q["summary"]["endpoint_total"],r["summary"]["endpoint_total"])

    def test_negative_pmi(self):
        r = study.cooccurrence_study(self.manifest("a b\na c\na c\na c\nb d\nb d\nb d"),
                                     window=1,min_count=1,include_words=True)
        e = next(e for e in r["pmi_examples"] if e["normalized_words"]==["a","b"])
        self.assertAlmostEqual(e["pmi_bits"],math.log2(14/16))
        self.assertLess(e["pmi_bits"],0)

    def test_no_pairs(self):
        for texts in ((None,None),("a\nb",),("a a a",)):
            with self.subTest(texts=texts):
                r = study.cooccurrence_study(self.manifest(*texts))
                self.assertEqual(r["summary"]["endpoint_total"],0)
                self.assertEqual(r["frequency_examples"],[])
                self.assertEqual(r["pmi_examples"],[])

    def test_record_accounting(self):
        r = study.cooccurrence_study(self.manifest("a b a","b c","a b a",None))
        for k in ("word_count","position_pair_visits","excluded_same_form_pairs",
                  "distinct_form_pair_occurrences"):
            self.assertEqual(sum(x[k] for x in r["records"]),r["summary"][k])

    def test_privacy_replay(self):
        p = self.manifest("privateword meri privateword meri")
        before = p.read_bytes()
        r = study.cooccurrence_study(p)
        self.assertEqual(r,study.cooccurrence_study(p))
        for v in ("privateword","private-title",str(p)):
            self.assertNotIn(v,json.dumps(r))
        self.assertEqual(before,p.read_bytes())
        self.assertIn("privateword",json.dumps(study.cooccurrence_study(p,include_words=True)))

    def test_budgets(self):
        p = self.manifest("a b c")
        for kw in ({"window":True},{"window":6},{"limit":0},{"min_count":0},{"include_words":1}):
            with self.subTest(kw=kw),self.assertRaises(ValueError):
                study.cooccurrence_study(p,**kw)
        for key in ("MAX_DISTINCT_PAIRS","MAX_VISITS"):
            with patch.object(study,key,1),self.assertRaises(ValueError):
                study.cooccurrence_study(p)
        r = study.cooccurrence_study(p,min_count=1,limit=1)
        self.assertEqual(r["summary"]["frequency_examples_omitted"],2)

    def test_cli(self):
        p = self.manifest("a b a")
        args = [sys.executable,"-m","klone.local_lyric_cooccurrence",str(p)]
        raw = subprocess.check_output(args)
        self.assertEqual(raw,subprocess.check_output(args))
        self.assertEqual(json.loads(raw),study.cooccurrence_study(p))
        fail = subprocess.run(args+["--window","0"],capture_output=True)
        self.assertEqual(fail.returncode,2)
        self.assertEqual(fail.stdout,b"")
